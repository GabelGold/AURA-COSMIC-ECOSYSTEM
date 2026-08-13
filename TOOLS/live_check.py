#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AURA live check — local, read-only health of this blueprint."""
from __future__ import annotations

import json
import platform
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]


def _ok(path: str) -> bool:
    return (ROOT / path).exists()


def collect() -> Dict[str, Any]:
    py = sys.version_info
    checks = {
        "nova.py": _ok("NOVA/nova.py"),
        "nova_pkg": _ok("NOVA/nova_pkg/__init__.py"),
        "monolith": _ok("NOVA/nova_pkg/monolith.py"),
        "boot_guard": _ok("NOVA/nova_boot_guard.py"),
        "destiny_core": _ok("DESTINY/destiny_archive/src/destiny_core.py"),
        "nlos_boot": _ok("NLOS/boot/unbreakable_boot.py"),
        "nlos_scheduler": _ok("NLOS/kernel/scheduler.py"),
        "aura_core": _ok("AURA/aura_core.py"),
        "zoe_engine": _ok("ZOE/zoe_engine.py"),
        "trio_config": _ok("TRIO/trio_config.json"),
        "master_control": _ok("AURA_MASTER_CONTROL.txt"),
        "aura_web": _ok("AURA/aura_web.py"),
        "health_check": _ok("TOOLS/health_check.py"),
        "auto_updater": _ok("TOOLS/auto_updater.py"),
        "a2a": _ok("AURA/a2a_economy.py"),
        "license": _ok("LICENSE"),
    }
    scheduler = ROOT / "NLOS" / "kernel" / "scheduler.py"
    scheduler_bytes = scheduler.stat().st_size if scheduler.exists() else 0
    checks["nlos_scheduler_not_stub"] = scheduler_bytes > 200
    failed = [k for k, v in checks.items() if not v]
    return {
        "ts": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "host": socket.gethostname(),
        "platform": platform.platform(),
        "python": ".".join(map(str, py[:3])),
        "python_ok": py >= (3, 11),
        "checks": checks,
        "failed": failed,
        "ok": not failed and py >= (3, 11),
        "nlos_scheduler_bytes": scheduler_bytes,
    }


def main() -> int:
    report = collect()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print()
    if report["ok"]:
        print("LIVE CHECK: OK")
        return 0
    print("LIVE CHECK: FAIL")
    for item in report["failed"]:
        print(f"  - {item}")
    if not report["python_ok"]:
        print("  - python < 3.11")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
