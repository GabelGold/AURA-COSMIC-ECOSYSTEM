"""Launch / stop programs for Ultimate tiles."""
from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Dict, Optional

from nova_pkg.ultimate.catalog import AppTile


def launch_tile(tile: AppTile) -> Dict[str, Any]:
    """Start URL, path, or shell command. Safe local only."""
    action = (tile.action or "").lower()
    target = tile.target or ""
    try:
        if action == "url":
            webbrowser.open(target)
            return {"ok": True, "mode": "url", "target": target}
        if action == "path":
            p = Path(target)
            if not p.exists():
                return {"ok": False, "error": f"nicht gefunden: {target}"}
            if sys.platform == "win32":
                os.startfile(str(p))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(p)])
            return {"ok": True, "mode": "path", "target": target}
        if action in ("cmd", "shell"):
            # no shell=True with untrusted input — we only use catalog cmds
            if sys.platform == "win32":
                subprocess.Popen(
                    target,
                    shell=True,
                    cwd=str(Path(r"C:\Users\cschm\NOVA")),
                    creationflags=0x08000000,
                )
            else:
                subprocess.Popen(target, shell=True)
            return {"ok": True, "mode": "cmd", "target": target[:120]}
        return {"ok": False, "error": f"unbekannte action: {action}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def stop_process_by_name(name: str) -> Dict[str, Any]:
    """Best-effort stop by process name (Windows)."""
    name = (name or "").strip()
    if not name or len(name) < 2:
        return {"ok": False, "error": "name fehlt"}
    if sys.platform != "win32":
        return {"ok": False, "error": "nur Windows"}
    try:
        r = subprocess.run(
            ["taskkill", "/IM", name if name.lower().endswith(".exe") else name + ".exe", "/F"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return {
            "ok": r.returncode == 0,
            "stdout": (r.stdout or "")[:200],
            "stderr": (r.stderr or "")[:200],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}
