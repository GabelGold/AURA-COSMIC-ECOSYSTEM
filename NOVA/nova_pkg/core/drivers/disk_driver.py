"""
Disk user-mode driver — free space, preferred paths, IO hints.
"""
from __future__ import annotations

import os
import shutil
import string
from pathlib import Path
from typing import Any, Dict, List, Optional


class DiskDriver:
    name = "disk"

    def volumes(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:/")
            if not root.exists():
                continue
            try:
                u = shutil.disk_usage(str(root))
                out.append(
                    {
                        "drive": f"{letter}:",
                        "total_gb": round(u.total / (1024**3), 2),
                        "free_gb": round(u.free / (1024**3), 2),
                        "used_pct": round(100.0 * (u.total - u.free) / max(1, u.total), 1),
                    }
                )
            except Exception as exc:
                out.append({"drive": f"{letter}:", "error": str(exc)})
        return out

    def preferred_scratch(self) -> str:
        """
        Prefer F: NOVA_SYSTEM for large artifacts if free, else temp, else C:Users.
        """
        candidates = [
            Path(r"F:\NOVA_SYSTEM\System_Logs"),
            Path(r"F:\NOVA_SYSTEM"),
            Path(os.environ.get("TEMP") or os.environ.get("TMP") or "."),
            Path.home() / "NOVA" / "scratch",
        ]
        best = None
        best_free = -1.0
        for c in candidates:
            try:
                root = c.anchor or str(c)[:3]
                u = shutil.disk_usage(root if len(root) >= 2 else str(c))
                free = u.free
                if free > best_free and (c.exists() or c.parent.exists() or str(c).startswith("F:")):
                    best_free = free
                    best = c
            except Exception:
                continue
        if best is None:
            best = Path(os.environ.get("TEMP") or ".")
        try:
            best.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        return str(best)

    def ensure_path(self, path: str) -> Dict[str, Any]:
        p = Path(path)
        try:
            p.mkdir(parents=True, exist_ok=True)
            return {"ok": True, "path": str(p)}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "path": str(p)}

    def status(self) -> Dict[str, Any]:
        vols = self.volumes()
        low = [v for v in vols if v.get("free_gb") is not None and float(v["free_gb"]) < 40]
        return {
            "driver": self.name,
            "volumes": vols,
            "preferred_scratch": self.preferred_scratch(),
            "low_space": low,
        }
