#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Combined health: blueprint files + live ports. Does not stop live Nova."""
from __future__ import annotations

import json
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import live_check  # noqa: E402


def _port_open(host: str, port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def collect() -> Dict[str, Any]:
    base = live_check.collect()
    ports = {
        "18791_live_nova": _port_open("127.0.0.1", 18791),
        "18790": _port_open("127.0.0.1", 18790),
        "8080": _port_open("127.0.0.1", 8080),
        "18794_aura_web": _port_open("127.0.0.1", 18794),
    }
    return {
        "ts": datetime.now(timezone.utc).isoformat(),
        "blueprint": base,
        "ports": ports,
        "ok": bool(base.get("ok")),
        "note": "18791 is the live C:\\Users\\cschm\\NOVA instance. Do not bind a second copy there.",
    }


def main() -> int:
    report = collect()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
