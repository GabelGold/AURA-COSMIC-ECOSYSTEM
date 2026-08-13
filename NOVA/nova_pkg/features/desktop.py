"""
nova_pkg.features.desktop — extracted capability tools (desktop.*).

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


class DesktopSendKeysTool(_MemoryBackedTool):
    """Tasten senden ans aktive Fenster — SendKeys-Syntax.
    Beispiele: 'Hallo' · '{ENTER}' · '^c' (Strg+C) · '%{F4}' (Alt+F4) · '{TAB}'"""
    name = "desktop.keys"
    description = "Tasten an aktives Fenster senden (SendKeys-Syntax). KRITISCH — sendet Eingaben überall."
    risk = CAP_RISK_CRITICAL
    args_schema = {"keys": "SendKeys-String (z.B. 'Hallo{ENTER}' oder '^c' für Strg+C)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        keys = args.get("keys", "")
        if not keys:
            return CapResult(False, error="keys fehlt")
        ok, err = desktop_send_keys(keys)
        if not ok:
            return CapResult(False, error=err or "SendKeys fehlgeschlagen")
        return CapResult(True, summary="⌨️ " + str(len(keys)) + " chars an aktives Fenster gesendet")

class DesktopClickTool(_MemoryBackedTool):
    """Maus-Klick an X/Y-Koordinate."""
    name = "desktop.click"
    description = "Maus-Klick an Bildschirm-Position. KRITISCH — kann ungewollte Aktionen auslösen."
    risk = CAP_RISK_CRITICAL
    args_schema = {
        "x": "X-Pixel", "y": "Y-Pixel",
        "button": "'left' | 'right' | 'middle' (default left)",
        "double": "optional bool — Doppelklick",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            x = int(args.get("x"))
            y = int(args.get("y"))
        except (TypeError, ValueError):
            return CapResult(False, error="x und y müssen Zahlen sein")
        button = args.get("button") or "left"
        double = bool(args.get("double"))
        ok, err = desktop_mouse_click(x, y, button, double)
        if not ok:
            return CapResult(False, error=err or "Klick fehlgeschlagen")
        return CapResult(True, summary="🖱️ " + ("Doppel-" if double else "") +
                                          button + "-Klick @ (" + str(x) + "," + str(y) + ")")

class DesktopCursorTool(_MemoryBackedTool):
    """Aktuelle Maus-Position abfragen (nützlich für 'wo soll ich klicken')."""
    name = "desktop.cursor"
    description = "Aktuelle Maus-Position abfragen."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        ok, (x, y), err = desktop_get_cursor_pos()
        if not ok:
            return CapResult(False, error=err or "Cursor-Pos nicht ermittelbar")
        return CapResult(True, output={"x": x, "y": y},
                         summary="🖱️ Cursor bei (" + str(x) + ", " + str(y) + ")")

class DesktopMoveTool(_MemoryBackedTool):
    """Maus NUR bewegen (kein Klick) — sichere Variante zum Beweis 'Maus
    steuerbar', ohne Approval-Friktion. LOW: kein Klick, keine Eingabe,
    kein File-System-Zugriff, kein Netz — nur Cursor-Position auf dem
    Bildschirm verschieben. Sichtbar fuer User, aber harmlos."""
    name = "desktop.move"
    description = "Maus an X/Y-Position bewegen — KEIN Klick. Sicherer Beweis-Pfad."
    risk = CAP_RISK_LOW
    args_schema = {"x": "X-Pixel", "y": "Y-Pixel"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            x = int(args.get("x"))
            y = int(args.get("y"))
        except (TypeError, ValueError):
            return CapResult(False, error="x und y müssen Zahlen sein")
        ok, err = desktop_mouse_move(x, y)
        if not ok:
            return CapResult(False, error=err or "Maus-Move fehlgeschlagen")
        return CapResult(True, output={"x": x, "y": y},
                         summary="🖱️ Maus bewegt nach (" + str(x) + ", " + str(y) + ") — ohne Klick")

__all__ = ['DesktopSendKeysTool', 'DesktopClickTool', 'DesktopCursorTool', 'DesktopMoveTool']
