"""
nova_pkg.features.system — extracted capability tools (system.*).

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


class SystemInfoTool(CapabilityTool):
    name = "system.info"
    description = "OS, RAM, Hostname, User, Disk, Uptime."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            info: Dict[str, Any] = {
                "os": platform.platform(),
                "system": platform.system(),
                "release": platform.release(),
                "hostname": platform.node(),
                "machine": platform.machine(),
                "user": os.environ.get("USERNAME") or os.environ.get("USER"),
                "cwd": os.getcwd(),
                "python": sys.version.split()[0],
                "pid": os.getpid(),
                "ram_gb": _detect_ram_gb(),
            }
            # Disk
            try:
                total, used, free = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + os.sep)
                info["disk_total_gb"] = round(total / (1024**3), 1)
                info["disk_free_gb"] = round(free / (1024**3), 1)
            except Exception:
                pass
            return CapResult(True, output=info,
                             summary=info["system"] + " " + info["release"] + " on " + (info["hostname"] or "?"))
        except Exception as exc:
            return CapResult(False, error=str(exc))

class SystemProfileTool(_MemoryBackedTool):
    """Zeigt Hardware-Erkennung + aktive NOVA-Variante. Read-only."""
    name = "system.profile"
    description = ("Hardware-Profil + aktive Variante (stdlib/enhanced/"
                   "premium) anzeigen. Erkennt automatisch CPU/RAM/GPU/Net.")
    risk = CAP_RISK_LOW
    args_schema = {"force": "'1' fuer Hardware-Cache neu laden"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        force = str(args.get("force") or "").strip() == "1"
        hw = _get_hardware(force=force)
        cur = _active_variant(self.memory)
        v = NOVA_VARIANTS.get(cur, NOVA_VARIANTS["stdlib"])
        L = [
            "🖥  Hardware-Profil",
            "  Plattform:    " + str(hw.get("platform", "?"))[:60],
            "  CPU-Cores:    " + str(hw.get("cpu_cores")),
            "  RAM total:    " + str(hw.get("ram_mb")) + " MB ("
                + str(round(hw.get("ram_mb", 0) / 1024, 1)) + " GB)",
            "  RAM frei:     " + str(hw.get("ram_available_mb")) + " MB",
            "  GPU:          " + str(hw.get("gpu") or "(keine)")[:60]
                + (" [dedicated]" if hw.get("gpu_dedicated") else ""),
            "  Internet:     " + ("ja" if hw.get("has_internet")
                                   else "offline"),
            "  Erkannter Tier: " + hw.get("tier", "?").upper(),
            "",
            "📦 Aktive Variante: " + v.get("icon", "") + " "
                + v.get("name", "?"),
            "  " + v.get("subtitle", ""),
            "",
            "  Empfohlen fuer deine Hardware: "
                + hw.get("recommended_variant", "stdlib"),
            "  Wechseln: 'system.set_profile variant=stdlib|enhanced|premium'",
        ]
        return CapResult(True,
                         output={"hardware": hw,
                                  "active_variant": cur,
                                  "variant_info": v,
                                  "all_variants": list(NOVA_VARIANTS.keys())},
                         summary="\n".join(L))

class SystemSetProfileTool(_MemoryBackedTool):
    """Setzt aktive NOVA-Variante (stdlib/enhanced/premium). MEDIUM."""
    name = "system.set_profile"
    description = ("Wechsle die NOVA-Variante: stdlib (alle PCs, "
                   "0 Dependencies), enhanced (8GB+ RAM, opt-in pip), "
                   "premium (16GB+ RAM, GPU, alles aus Spec 7).")
    risk = CAP_RISK_MEDIUM
    args_schema = {"variant": "stdlib | enhanced | premium",
                   "confirm_hardware_mismatch":
                       "'JA' wenn Variante > empfohlen"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        v = (args.get("variant") or "").strip().lower()
        if v not in NOVA_VARIANTS:
            return CapResult(False, error="variant muss "
                             + "/".join(NOVA_VARIANTS.keys()) + " sein")
        hw = _get_hardware()
        rec = hw.get("recommended_variant", "stdlib")
        # Wenn User auf hoehere Variante geht als empfohlen -> warnen
        order = {"stdlib": 0, "enhanced": 1, "premium": 2}
        if order[v] > order[rec]:
            if str(args.get("confirm_hardware_mismatch") or "").strip().upper() != "JA":
                return CapResult(False, error="Hardware-Tier ist '"
                                 + hw.get("tier", "?") + "' (Empfehlung: "
                                 + rec + "). Variante '" + v + "' braucht "
                                 + NOVA_VARIANTS[v].get("hardware_min",
                                                         "mehr Hardware")
                                 + ". Wenn du es trotzdem willst: "
                                 + "'system.set_profile variant=" + v
                                 + " confirm_hardware_mismatch=JA'")
        self.memory.set_config("nova_variant", v)
        self.memory.set_config("nova_variant_set_at", _now())
        return CapResult(True,
                         output={"variant": v,
                                  "info": NOVA_VARIANTS[v]},
                         summary="✅ Variante gewechselt zu: "
                                  + NOVA_VARIANTS[v].get("icon", "") + " "
                                  + NOVA_VARIANTS[v].get("name", v)
                                  + " — '" + NOVA_VARIANTS[v].get("subtitle",
                                                                    "") + "'")


# ── GROK VOICE BRIDGE (xAI Realtime API) ────────────────────────────────
# Tier-1 (heute): Stdlib HTTP-Client gegen xAI's REST-Endpoint. Echtes
# WebSocket-Realtime ist in Phase 19 geplant (~200 Zeilen RFC 6455).
# Bis dahin: synchroner Voice-Chat ueber xAI's /v1/chat/completions mit
# Voice-Mode (Audio-Input/Output Base64). Fallback bei fehlendem Key oder
# Internet: Windows-TTS+STT lokal.

__all__ = ['SystemInfoTool', 'SystemProfileTool', 'SystemSetProfileTool']
