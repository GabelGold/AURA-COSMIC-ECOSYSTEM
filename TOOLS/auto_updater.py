#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Report-only updater. Never writes into C:\\Users\\cschm\\NOVA or AI_SYSTEM."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
PROTECTED = [
    Path(r"C:\Users\cschm\NOVA"),
    Path(r"C:\Users\cschm\AI_SYSTEM"),
]


def _git(args: list[str]) -> str:
    try:
        p = subprocess.run(
            ["git", *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=20,
        )
        return (p.stdout or p.stderr or "").strip()
    except Exception as exc:
        return f"git-error: {exc}"


def collect() -> Dict[str, Any]:
    return {
        "root": str(ROOT),
        "protected_live_trees": [str(p) for p in PROTECTED],
        "applies_updates": False,
        "git_status": _git(["status", "-sb"]),
        "git_remote": _git(["remote", "-v"]),
        "hint": "Pull only inside this tree. Live-Nova is never overwritten by this tool.",
    }


def main() -> int:
    print(json.dumps(collect(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
