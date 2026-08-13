"""
nova_pkg.features.telegram_tools — extracted capability tools (telegram.*).

P5/P8 extract. Bodies are verbatim from the monolith. Free names
(helpers, constants) are hydrated from monolith at import via `_hydrate()`.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Set

from nova_pkg.core.types import (
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)
from nova_pkg.core.tools_base import CapabilityTool, MemoryBackedTool
from nova_pkg.features.pathutil import cap_resolve_path, cap_truncate

_cap_resolve_path = cap_resolve_path
_cap_truncate = cap_truncate
_MemoryBackedTool = MemoryBackedTool


def _hydrate() -> None:
    """Selective hydrate: only free names referenced in this module (AST)."""
    from nova_pkg.core.mono_lazy import selective_hydrate
    selective_hydrate(globals(), module_file=__file__)


_hydrate()


class TelegramStartTool(_MemoryBackedTool):
    name = "telegram.start"
    description = "Telegram-Bot starten — empfängt Nachrichten + leitet an NOVA-Chat weiter."
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "token": "Bot-Token von @BotFather (oder leer wenn in config gespeichert)",
        "chat_ids": "optional kommagetrennt — Allowlist (sonst alle erlaubt)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        global _TELEGRAM_BRIDGE
        token = (args.get("token") or "").strip() or self.memory.get_config("telegram_token", "")
        if not token:
            return CapResult(False, error="Bot-Token fehlt. Setze in Settings oder als arg 'token'.")
        # Save token in config for next time
        self.memory.set_config("telegram_token", token)
        chat_ids_raw = (args.get("chat_ids") or "").strip()
        chat_ids = []
        if chat_ids_raw:
            try:
                chat_ids = [int(x.strip()) for x in chat_ids_raw.split(",") if x.strip()]
            except ValueError:
                return CapResult(False, error="chat_ids müssen Zahlen sein")
        # Stop old bridge if any
        if _TELEGRAM_BRIDGE and _TELEGRAM_BRIDGE._running:
            _TELEGRAM_BRIDGE.stop()
        # Define handler — leitet Telegram-Message an NOVA's chat-Pipeline
        def handler(text: str, chat_id: int) -> str:
            try:
                # Simulate /chat-Call: nutze grounded_chat
                from_ollama = OllamaBackend()
                result = grounded_chat(self.memory, from_ollama, None, text, max_iterations=1)
                response = result.get("response", "")
                marker = result.get("marker", "")
                if marker and not response.lstrip().startswith(marker):
                    response = marker + " " + response
                return response[:3900]  # Telegram-Limit
            except Exception as exc:
                return "⚠️ " + str(exc)[:300]
        _TELEGRAM_BRIDGE = TelegramBridge(self.memory, token, chat_ids, handler)
        ok = _TELEGRAM_BRIDGE.start()
        if not ok:
            return CapResult(False, error=_TELEGRAM_BRIDGE._last_error or "Start fehlgeschlagen")
        me = _TELEGRAM_BRIDGE.get_me()
        bot_name = me.get("result", {}).get("username", "?") if me.get("ok") else "?"
        return CapResult(True, output={"bot": bot_name, "status": _TELEGRAM_BRIDGE.status()},
                         summary="📲 Telegram-Bot @" + bot_name + " läuft. Schreib ihm auf Telegram.")

class TelegramStopTool(_MemoryBackedTool):
    name = "telegram.stop"
    description = "Telegram-Bot stoppen."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        global _TELEGRAM_BRIDGE
        if not _TELEGRAM_BRIDGE or not _TELEGRAM_BRIDGE._running:
            return CapResult(True, summary="Telegram-Bot war nicht aktiv")
        _TELEGRAM_BRIDGE.stop()
        return CapResult(True, summary="📲 Telegram-Bot gestoppt")

class TelegramSendTool(_MemoryBackedTool):
    name = "telegram.send"
    description = "Nachricht an Telegram-Chat senden (proaktiv von NOVA)."
    risk = CAP_RISK_MEDIUM
    args_schema = {"chat_id": "Telegram chat_id (numerisch)", "text": "Nachricht"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        global _TELEGRAM_BRIDGE
        if not _TELEGRAM_BRIDGE:
            return CapResult(False, error="Telegram-Bot nicht gestartet. Erst telegram.start.")
        try:
            chat_id = int(args.get("chat_id", 0))
        except (TypeError, ValueError):
            return CapResult(False, error="chat_id muss Zahl sein")
        text = (args.get("text") or "").strip()
        if not text:
            return CapResult(False, error="text fehlt")
        res = _TELEGRAM_BRIDGE.send_message(chat_id, text)
        if not res.get("ok"):
            return CapResult(False, error=str(res.get("error") or res.get("detail") or "?"))
        return CapResult(True, summary="📲 Gesendet an " + str(chat_id))

class TelegramStatusTool(_MemoryBackedTool):
    name = "telegram.status"
    description = "Telegram-Bot Status zeigen."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        global _TELEGRAM_BRIDGE
        if not _TELEGRAM_BRIDGE:
            return CapResult(True, output={"running": False},
                             summary="Telegram-Bot nicht gestartet")
        st = _TELEGRAM_BRIDGE.status()
        return CapResult(True, output=st,
                         summary=("📲 läuft" if st["running"] else "gestoppt") +
                                  " · Nachrichten: rx=" + str(st["stats"]["messages_received"]) +
                                  " tx=" + str(st["stats"]["messages_sent"]) +
                                  " err=" + str(st["stats"]["errors"]))

__all__ = ['TelegramStartTool', 'TelegramStopTool', 'TelegramSendTool', 'TelegramStatusTool']
