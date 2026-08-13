#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZOE host-identity engine.

Named after the development host (profile.json host=ZOE). Created for the
blueprint because no standalone zoe_engine.py was found.
"""
from __future__ import annotations

import json
import platform
import socket
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
CFG = Path(__file__).with_name("zoe_config.json")


def host_profile() -> Dict[str, Any]:
    cfg: Dict[str, Any] = {}
    if CFG.exists():
        cfg = json.loads(CFG.read_text(encoding="utf-8"))
    backup = ROOT / "BACKUP" / "zoe_host_profile.json"
    observed = {}
    if backup.exists():
        try:
            observed = json.loads(backup.read_text(encoding="utf-8"))
        except Exception:
            observed = {"error": "unreadable backup profile"}
    return {
        "config": cfg,
        "runtime": {
            "hostname": socket.gethostname(),
            "fqdn": socket.getfqdn(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "observed_from_f_stick": observed,
    }


def main() -> int:
    print(json.dumps(host_profile(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
