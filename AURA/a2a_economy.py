#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A2A economy skeleton — local ledger only. No network, no real money."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "AURA" / "a2a_ledger.sqlite"


def _connect() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB))
    con.execute(
        """CREATE TABLE IF NOT EXISTS ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            agent TEXT NOT NULL,
            kind TEXT NOT NULL,
            units INTEGER NOT NULL,
            note TEXT
        )"""
    )
    con.commit()
    return con


def credit(agent: str, units: int, note: str = "") -> Dict[str, Any]:
    ts = datetime.now(timezone.utc).isoformat()
    con = _connect()
    con.execute(
        "INSERT INTO ledger(ts,agent,kind,units,note) VALUES(?,?,?,?,?)",
        (ts, agent, "credit", int(units), note),
    )
    con.commit()
    con.close()
    return {"ok": True, "agent": agent, "units": units, "ts": ts}


def balance(agent: str | None = None) -> List[Dict[str, Any]]:
    con = _connect()
    if agent:
        rows = con.execute(
            "SELECT agent, SUM(CASE kind WHEN 'credit' THEN units ELSE -units END) FROM ledger WHERE agent=? GROUP BY agent",
            (agent,),
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT agent, SUM(CASE kind WHEN 'credit' THEN units ELSE -units END) FROM ledger GROUP BY agent"
        ).fetchall()
    con.close()
    return [{"agent": a, "balance": b or 0} for a, b in rows]


def main() -> int:
    p = argparse.ArgumentParser(description="A2A local ledger")
    p.add_argument("command", nargs="?", default="balances", choices=["balances", "credit"])
    p.add_argument("--agent", default="nova")
    p.add_argument("--units", type=int, default=1)
    p.add_argument("--note", default="bootstrap")
    args = p.parse_args()
    if args.command == "credit":
        print(json.dumps(credit(args.agent, args.units, args.note), indent=2))
        return 0
    print(json.dumps({"balances": balance()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
