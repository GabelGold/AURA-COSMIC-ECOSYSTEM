"""
Display user-mode driver — screen metrics via Win32 when available.
"""
from __future__ import annotations

import sys
from typing import Any, Dict


class DisplayDriver:
    name = "display"

    def probe(self) -> Dict[str, Any]:
        if sys.platform != "win32":
            return {"ok": False, "error": "not windows", "width": 0, "height": 0}
        try:
            import ctypes

            user32 = ctypes.windll.user32
            # SM_CXSCREEN = 0, SM_CYSCREEN = 1
            w = int(user32.GetSystemMetrics(0))
            h = int(user32.GetSystemMetrics(1))
            return {
                "ok": True,
                "width": w,
                "height": h,
                "pixels": w * h,
                "primary": True,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc), "width": 0, "height": 0}

    def status(self) -> Dict[str, Any]:
        p = self.probe()
        p["driver"] = self.name
        return p
