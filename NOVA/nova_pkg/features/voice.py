"""
nova_pkg.features.voice — extracted capability tools (voice.*).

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


class VoiceListenTool(CapabilityTool):
    """Offline-STT via Windows System.Speech.Recognition (deutsche Stimmerkennung)."""
    name = "voice.listen"
    description = "Mikrofon hören + zu Text transkribieren — offline via Windows Speech Recognition."
    risk = CAP_RISK_LOW
    args_schema = {
        "language": "'de' oder 'en'",
        "timeout_sec": "max. Sekunden zu hören (default 8)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        lang = args.get("language") or "de"
        try:
            timeout = int(args.get("timeout_sec") or 8)
        except (TypeError, ValueError):
            timeout = 8
        ok, text, err = recognize_from_microphone(lang, timeout)
        if not ok:
            return CapResult(False, error="STT: " + (err or "?"))
        return CapResult(True, output={"text": text, "language": lang},
                         summary="🎤 erkannt: \"" + text + "\"")

class VoiceSpeakTool(CapabilityTool):
    """Offline-TTS via Windows System.Speech. Mode 'play' spielt direkt
    aus dem Lautsprecher (Default bei NOVA-Boot/Voice-Loop), 'file'
    schreibt nur .wav, 'both' macht beides.
    Defaults werden aus nova_config gelesen wenn Args nicht gesetzt:
    voice_rate, voice_volume, voice_lang, voice_default_mode."""
    name = "voice.speak"
    description = ("Text mit Windows-Stimme sprechen (Hedda DE / Zira EN). "
                   "Default-Mode: lautsprecher. Offline.")
    risk = CAP_RISK_LOW
    args_schema = {
        "text": "zu sprechender Text",
        "language": "'de' oder 'en' (default aus config oder 'de')",
        "rate": "-10..+10 Sprechtempo (default aus config oder 0)",
        "volume": "0..100 (default aus config oder 90)",
        "mode": "'play' (default, hoerbar) | 'file' (nur wav) | 'both'",
        "output": "optional Ausgabepfad (nur bei mode=file/both)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        text = (args.get("text") or "").strip()
        if not text:
            return CapResult(False, error="text fehlt")
        # Config-Defaults laden — defensive (self.memory ist evtl. None,
        # weil VoiceSpeakTool stateless registriert ist)
        cfg_rate, cfg_vol, cfg_lang, cfg_mode = "0", "90", "de", "play"
        _mem = getattr(self, "memory", None)
        if _mem is None:
            _mem = _NOVA_MEMORY_GLOBAL  # Module-level fallback
        if _mem is not None:
            try:
                cfg_rate = _mem.get_config("voice_rate", "0") or "0"
                cfg_vol = _mem.get_config("voice_volume", "90") or "90"
                cfg_lang = _mem.get_config("voice_lang", "de") or "de"
                cfg_mode = (_mem.get_config(
                    "voice_default_mode", "play") or "play")
            except Exception:
                pass
        lang = (args.get("language") or cfg_lang).strip().lower()
        try:
            rate = int(args.get("rate") if args.get("rate") is not None
                       else cfg_rate)
        except Exception:
            rate = 0
        try:
            volume = int(args.get("volume") if args.get("volume") is not None
                         else cfg_vol)
        except Exception:
            volume = 90
        mode = (args.get("mode") or cfg_mode).strip().lower()
        if mode not in ("play", "file", "both"):
            mode = "play"
        # Output-Pfad nur bei file/both
        if mode in ("file", "both"):
            out = args.get("output")
            if out:
                output_path = _cap_resolve_path(out)
            else:
                import tempfile
                output_path = (Path(tempfile.gettempdir())
                               / ("nova_speak_"
                                  + str(int(time.time() * 1000)) + ".wav"))
        else:
            # Play-only: dummy-path, wird nicht genutzt
            output_path = Path("nul" if sys.platform == "win32"
                               else "/dev/null")
        ok, err = synthesize_speech_to_file(
            text, output_path, lang, rate, volume, mode)
        if not ok:
            return CapResult(False, error="TTS fehlgeschlagen: "
                             + (err or "?"))
        # Output je nach Mode
        out_info = {"language": lang, "chars": len(text),
                    "mode": mode, "rate": rate, "volume": volume}
        if mode in ("file", "both"):
            try:
                size = output_path.stat().st_size
                out_info["path"] = str(output_path)
                out_info["size_bytes"] = size
                summary = ("🔊 Audio "
                           + ("gesprochen + " if mode == "both" else "")
                           + "erzeugt (" + str(round(size / 1024, 1))
                           + " KB, " + str(len(text)) + " chars)")
            except Exception:
                summary = "🔊 Audio erzeugt (" + str(len(text)) + " chars)"
        else:
            summary = ("🔊 Gesprochen — " + str(len(text)) + " chars, "
                       + lang + ", rate=" + str(rate) + ", vol="
                       + str(volume))
        return CapResult(True, output=out_info, summary=summary)

class VoiceConfigSetTool(CapabilityTool):
    """Block ZZ-13: Persistiert TTS-Defaults (rate/volume/lang/mode)
    in nova_config. Damit muss bei voice.speak nicht jedes Mal alles
    mit angegeben werden — und Wake-Word + nova.welcome nutzen
    automatisch deine Voreinstellung."""
    name = "voice.config_set"
    description = ("Setzt Default-Werte fuer Sprach-Ausgabe (rate, volume, "
                   "lang, mode). Persistent ueber Restarts.")
    risk = CAP_RISK_LOW
    args_schema = {"rate": "-10..+10",
                   "volume": "0..100",
                   "lang": "'de' oder 'en'",
                   "mode": "'play' | 'file' | 'both'"}

    def __init__(self, memory=None):
        # Optional-Memory damit Tool als stateless oder memory-backed
        # registriert werden kann
        self.memory = memory or _NOVA_MEMORY_GLOBAL

    def execute(self, args: Dict[str, Any]) -> CapResult:
        changed = []
        if args.get("rate") is not None:
            try:
                r = max(-10, min(10, int(args["rate"])))
                self.memory.set_config("voice_rate", str(r))
                changed.append("rate=" + str(r))
            except Exception:
                pass
        if args.get("volume") is not None:
            try:
                v = max(0, min(100, int(args["volume"])))
                self.memory.set_config("voice_volume", str(v))
                changed.append("volume=" + str(v))
            except Exception:
                pass
        if args.get("lang"):
            lang = str(args["lang"]).strip().lower()
            if lang in ("de", "en"):
                self.memory.set_config("voice_lang", lang)
                changed.append("lang=" + lang)
        if args.get("mode"):
            mode = str(args["mode"]).strip().lower()
            if mode in ("play", "file", "both"):
                self.memory.set_config("voice_default_mode", mode)
                changed.append("mode=" + mode)
        if not changed:
            return CapResult(False, error="Keine guelt. Args. "
                             "Erwartet: rate/volume/lang/mode")
        return CapResult(True, output={"changed": changed},
                         summary="🎚 Voice-Config: " + ", ".join(changed))

class VoiceConfigGetTool(CapabilityTool):
    """Block ZZ-13: Zeigt aktuelle TTS-Defaults."""
    name = "voice.config_get"
    description = "Zeigt aktuelle Default-Werte fuer Sprach-Ausgabe."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory=None):
        self.memory = memory or _NOVA_MEMORY_GLOBAL

    def execute(self, args: Dict[str, Any]) -> CapResult:
        cfg = {
            "rate": self.memory.get_config("voice_rate", "0"),
            "volume": self.memory.get_config("voice_volume", "90"),
            "lang": self.memory.get_config("voice_lang", "de"),
            "mode": self.memory.get_config("voice_default_mode", "play"),
        }
        L = ["🎚 Voice-Defaults:",
             "  rate:   " + str(cfg["rate"]) + " (-10 langsam, +10 schnell)",
             "  volume: " + str(cfg["volume"]) + " (0-100)",
             "  lang:   " + str(cfg["lang"]) + " (de oder en)",
             "  mode:   " + str(cfg["mode"]) + " (play=hoerbar, file=wav, both)"]
        return CapResult(True, output=cfg, summary="\n".join(L))

__all__ = ['VoiceListenTool', 'VoiceSpeakTool', 'VoiceConfigSetTool', 'VoiceConfigGetTool']
