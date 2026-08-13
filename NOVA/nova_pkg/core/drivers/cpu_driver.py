"""
CPU user-mode driver — affinity, priority, topology awareness.
"""
from __future__ import annotations

import os
import platform
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class CpuTopology:
    logical: int
    platform: str
    processor: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "logical": self.logical,
            "platform": self.platform,
            "processor": self.processor,
        }


class CpuDriver:
    name = "cpu"

    def __init__(self) -> None:
        self._logical = os.cpu_count() or 1

    def probe(self) -> CpuTopology:
        return CpuTopology(
            logical=self._logical,
            platform=platform.platform(),
            processor=platform.processor() or platform.machine(),
        )

    def recommend_workers(self, heavy: bool = False) -> int:
        n = self._logical
        if heavy:
            return max(1, n - 1)
        return max(1, min(4, n // 2 or 1))

    def set_process_priority(self, level: str = "normal") -> Dict[str, Any]:
        """
        level: low | normal | high | realtime(best-effort)
        Windows via ctypes; no-op elsewhere.
        """
        level = (level or "normal").lower()
        if sys.platform != "win32":
            return {"ok": False, "error": "not windows", "level": level}
        try:
            import ctypes

            # PROCESS_* priority classes
            mapping = {
                "low": 0x00000040,  # IDLE
                "below": 0x00004000,
                "normal": 0x00000020,
                "above": 0x00008000,
                "high": 0x00000080,
                "realtime": 0x00000100,
            }
            cls = mapping.get(level, mapping["normal"])
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ok = bool(ctypes.windll.kernel32.SetPriorityClass(handle, cls))
            return {"ok": ok, "level": level, "class": cls}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "level": level}

    def set_affinity_mask(self, mask: Optional[int] = None) -> Dict[str, Any]:
        """Bind process to CPU mask (bit0=CPU0). None = all logical CPUs."""
        if mask is None:
            mask = (1 << self._logical) - 1
        if sys.platform != "win32":
            return {"ok": False, "error": "not windows", "mask": mask}
        try:
            import ctypes

            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ok = bool(ctypes.windll.kernel32.SetProcessAffinityMask(handle, ctypes.c_size_t(mask)))
            return {"ok": ok, "mask": mask, "logical": self._logical}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "mask": mask}

    def status(self) -> Dict[str, Any]:
        return {
            "driver": self.name,
            "topology": self.probe().to_dict(),
            "recommend_workers": self.recommend_workers(),
            "recommend_workers_heavy": self.recommend_workers(heavy=True),
        }
