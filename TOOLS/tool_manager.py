#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inventory Python tools inside this blueprint."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"__pycache__", ".git", "site", "node_modules"}


def list_tools() -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []
    for folder in ("TOOLS", "TRIO", "AURA", "ZOE", "NOVA", "NLOS", "DESTINY"):
        base = ROOT / folder
        if not base.exists():
            continue
        for path in base.rglob("*.py"):
            if any(part in SKIP for part in path.parts):
                continue
            if path.name.startswith("test_"):
                continue
            found.append({
                "rel": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
            })
    found.sort(key=lambda x: x["rel"])
    return found


def main() -> int:
    items = list_tools()
    print(json.dumps({"count": len(items), "tools": items}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
