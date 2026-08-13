#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SQLite VACUUM/ANALYZE for blueprint DBs only. Never touches the live 166 MB DB."""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = [
    ROOT / "NOVA" / "data" / "nova_memory.sqlite",
    ROOT / "NLOS" / "memory" / "nlos_memory.db",
    ROOT / "DESTINY" / "destiny_archive" / "destiny_memory.sqlite",
]


def optimize(path: Path, apply: bool) -> str:
    if not path.exists():
        return f"SKIP missing {path}"
    if apply:
        con = sqlite3.connect(str(path))
        try:
            con.execute("ANALYZE")
            con.execute("VACUUM")
            con.commit()
        finally:
            con.close()
        return f"OPTIMIZED {path} ({path.stat().st_size} bytes)"
    return f"DRY {path} ({path.stat().st_size} bytes)"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true", help="VACUUM+ANALYZE ausführen")
    args = p.parse_args()
    for db in ALLOWED:
        print(optimize(db, args.apply))
    print("Live-DB C:\\Users\\cschm\\AI_SYSTEM\\data\\nova_memory.sqlite wird nie angefasst.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
