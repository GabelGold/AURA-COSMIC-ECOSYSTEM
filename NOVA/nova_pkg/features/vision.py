"""
nova_pkg.features.vision — extracted capability tools (vision.*).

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


class ScreenshotTool(_MemoryBackedTool):
    """Screenshot des Desktops oder aktivien Fensters (PowerShell-basiert, stdlib only)."""
    name = "vision.screenshot"
    description = "Screenshot machen (full screen oder aktives Fenster) — PNG-Datei."
    risk = CAP_RISK_LOW
    args_schema = {"region": "'full' (default) | 'active_window'", "output": "optional Pfad"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        region = args.get("region") or "full"
        if region not in ("full", "active_window"):
            return CapResult(False, error="region muss 'full' oder 'active_window' sein")
        output = args.get("output")
        if not output:
            import tempfile
            output = str(Path(tempfile.gettempdir()) /
                         ("nova_screenshot_" + str(int(time.time()*1000)) + ".png"))
        output_path = _cap_resolve_path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        ok, err = take_screenshot(output_path, region)
        if not ok:
            return CapResult(False, error=err or "Screenshot fehlgeschlagen")
        size = output_path.stat().st_size
        return CapResult(True, output={"path": str(output_path), "size_bytes": size,
                                       "region": region},
                         summary="📸 Screenshot (" + str(round(size/1024, 1)) + " KB) → " +
                                  output_path.name)

class VisionDescribeTool(_MemoryBackedTool):
    """Bild beschreiben via Free-First-Chain (lokal Ollama → Gemini)."""
    name = "vision.describe"
    description = ("Bild beschreiben/analysieren. Free-First: nutzt lokales "
                   "Ollama-Vision-Modell wenn installiert, sonst Gemini "
                   "(kostenlos). Cloud-Call nur wenn Privacy-Mode != 'never'.")
    risk = CAP_RISK_MEDIUM  # Bild kann an Cloud gehen (Privacy-Mode entscheidet)
    args_schema = {
        "image_path": "Pfad zum Bild (PNG/JPG/WEBP)",
        "prompt": "optional — was soll analysiert werden",
        "model": "optional Cloud-Modell (default gemini-2.5-flash)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        img_path = (args.get("image_path") or "").strip()
        if not img_path:
            return CapResult(False, error="image_path fehlt")
        p = _cap_resolve_path(img_path)
        if not p.exists():
            return CapResult(False, error="Datei nicht gefunden: " + str(p))
        prompt = (args.get("prompt") or
                  "Was siehst du auf diesem Bild? Beschreibe es auf deutsch, knapp und präzise.")
        model = args.get("model") or "gemini-2.5-flash"
        t0 = time.perf_counter()
        description, provider = vision_describe(self.memory, p, prompt, model)
        duration = int((time.perf_counter() - t0) * 1000)
        if provider.startswith("error"):
            return CapResult(False, error=description)
        emoji = "🏠" if provider.startswith("ollama") else "☁️"
        return CapResult(True, output={"image_path": str(p), "prompt": prompt,
                                       "description": description, "duration_ms": duration,
                                       "provider": provider},
                         summary=emoji + " " + provider + " (" + str(duration) + "ms): " +
                                  description[:200])

class ScreenshotAndDescribeTool(_MemoryBackedTool):
    """Composite: Screenshot + Free-First-Vision (lokal bevorzugt)."""
    name = "vision.see"
    description = ("Screenshot + Beschreibung. Free-First: lokales Ollama-"
                   "Vision-Modell bevorzugt (100% privat), sonst Gemini.")
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "region": "'full' | 'active_window' (default full)",
        "prompt": "optional — Frage an die KI",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        region = args.get("region") or "full"
        prompt = (args.get("prompt") or
                  "Was siehst du auf diesem Screenshot meines Desktops? "
                  "Beschreibe es auf deutsch.")
        import tempfile
        shot = Path(tempfile.gettempdir()) / ("nova_see_" + str(int(time.time()*1000)) + ".png")
        ok, err = take_screenshot(shot, region)
        if not ok:
            return CapResult(False, error="Screenshot: " + (err or "?"))
        try:
            description, provider = vision_describe(self.memory, shot, prompt)
        finally:
            try:
                shot.unlink()
            except Exception:
                pass
        if provider.startswith("error"):
            return CapResult(False, error=description)
        emoji = "🏠" if provider.startswith("ollama") else "👁️"
        return CapResult(True, output={"region": region, "prompt": prompt,
                                       "description": description, "provider": provider},
                         summary=emoji + " " + provider + ": " + description[:280])


# ── INTERAKTIVE WEB-/DESKTOP-AUTOMATISIERUNG (gated) ──────────────────────
# Christians Wunsch: NOVA soll Webseiten bedienen wie ein Mensch
# (Formulare, Buttons, Dropdowns, Tippen, Pop-ups, Datei-Upload-Dialog).
# EHRLICH: kein Selenium/Playwright (das braeche stdlib-only/Lizenz) —
# stattdessen vision-gefuehrt ueber die vorhandenen Primitive
# (take_screenshot + gemini_vision_describe + desktop_mouse_click/keys).
# Best-effort, NICHT bombensicher auf dynamischen Seiten -> robuste
# Fehlerbehandlung fest eingebaut (verifizieren, Retries, bei Haengen
# Screenshot + Uebergabe an den Menschen). CAPTCHAs werden ERKANNT und
# an den Menschen uebergeben — NICHT automatisch geloest (kein
# Umgehungs-/Missbrauchswerkzeug). CRITICAL -> immer Freigabe noetig.

__all__ = ['ScreenshotTool', 'VisionDescribeTool', 'ScreenshotAndDescribeTool']
