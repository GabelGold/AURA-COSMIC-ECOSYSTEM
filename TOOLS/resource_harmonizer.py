#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resource report only.

Does NOT drop caches, does NOT run cleanmgr, does NOT delete /tmp,
does NOT change process priorities. Those actions from the source prompt
are unsafe for a default blueprint tool.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from typing import Any, Dict


def _bytes_to_mb(n: int) -> float:
    return round(n / (1024 * 1024), 2)


def snapshot() -> Dict[str, Any]:
    cpu = os.cpu_count() or 0
    usage = {}
    for letter in "CDEFGHI":
        drive = f"{letter}:\\"
        if os.path.exists(drive):
            try:
                du = shutil.disk_usage(drive)
                usage[drive] = {
                    "total_mb": _bytes_to_mb(du.total),
                    "free_mb": _bytes_to_mb(du.free),
                    "used_percent": round(100 * (1 - du.free / du.total), 1) if du.total else None,
                }
            except OSError as exc:
                usage[drive] = {"error": str(exc)}
    mem_hint = None
    try:
        import ctypes
        class MBI(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        m = MBI()
        m.dwLength = ctypes.sizeof(MBI)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            mem_hint = {
                "load_percent": int(m.dwMemoryLoad),
                "total_mb": _bytes_to_mb(int(m.ullTotalPhys)),
                "avail_mb": _bytes_to_mb(int(m.ullAvailPhys)),
            }
    except Exception:
        mem_hint = {"note": "memory snapshot unavailable (non-Windows or access denied)"}
    return {
        "ts": datetime.now(timezone.utc).isoformat(),
        "cpu_count": cpu,
        "memory": mem_hint,
        "disks": usage,
        "actions_taken": [],
        "policy": "report_only",
    }


def main() -> int:
    print(json.dumps(snapshot(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
