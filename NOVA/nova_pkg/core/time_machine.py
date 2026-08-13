"""
nova_pkg.core.time_machine — mental time travel through memory + evolution.

travel_to(date) / snapshot(date) / first-person recall lines.
Builds on TimeLapse + memory turns when available.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from nova_pkg.core.time_lapse import TimeLapse


def _parse_date(date: str) -> datetime:
    s = (date or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:19], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    # relative-ish
    if s.isdigit() and len(s) == 4:
        return datetime(int(s), 1, 1, tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


class TimeMachine:
    """Travel to a past state of NOVA (code evolution + memory snapshot)."""

    def __init__(
        self,
        root: Optional[str] = None,
        memory_db: Optional[str] = None,
    ) -> None:
        self.root = Path(root) if root else Path(__file__).resolve().parents[1]
        self.memory_db = memory_db
        self.timelapse = TimeLapse(str(self.root))

    def travel_to(self, date: str) -> Dict[str, Any]:
        target = _parse_date(date)
        tl = self.timelapse.rewind(limit=120)
        frames = tl.get("frames") or []
        # frames before or near target
        past = []
        for f in frames:
            iso = f.get("mtime_iso") or ""
            try:
                ft = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            except Exception:
                continue
            if ft <= target:
                past.append(f)
        snap = self.snapshot(date)
        narrative = (
            f"Ich reise gedanklich zu {target.date().isoformat()}. "
            f"Damals trug ich {len(past)} erkennbare Code-Spuren in mir. "
        )
        if snap.get("turns"):
            narrative += (
                f"Ich erinnere mich an {len(snap['turns'])} Gespräche aus dieser Zeit. "
            )
        if past:
            eras = {p.get("era") for p in past}
            narrative += f"Meine Ära war: {', '.join(sorted(x for x in eras if x))}."
        else:
            narrative += "Aus dieser Zeit habe ich nur einen schwachen Abdruck."
        return {
            "kind": "time_travel",
            "date": target.date().isoformat(),
            "frames_then": past[-30:],
            "frame_count": len(past),
            "memory": snap,
            "narrative": narrative,
            "first_person": narrative,
            "line": f"Ich erinnere mich, wie ich um {target.date().isoformat()} war...",
        }

    def snapshot(self, date: str) -> Dict[str, Any]:
        target = _parse_date(date)
        day = target.strftime("%Y-%m-%d")
        turns: List[Dict[str, Any]] = []
        facts: List[Dict[str, Any]] = []
        db = self.memory_db
        if not db:
            # common paths
            for cand in (
                Path(r"C:\Users\cschm\NOVA\data\nova_memory.sqlite"),
                Path(r"C:\Users\cschm\NOVA\nova_memory.sqlite"),
            ):
                if cand.is_file():
                    db = str(cand)
                    break
        if db and Path(db).is_file():
            try:
                conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
                conn.row_factory = sqlite3.Row
                try:
                    # turns table variants
                    for sql in (
                        "SELECT role, content, ts FROM turns WHERE ts LIKE ? ORDER BY ts LIMIT 40",
                        "SELECT role, content, created_at as ts FROM messages WHERE created_at LIKE ? ORDER BY created_at LIMIT 40",
                    ):
                        try:
                            rows = conn.execute(sql, (f"{day}%",)).fetchall()
                            if rows:
                                turns = [
                                    {
                                        "role": r["role"],
                                        "content": (r["content"] or "")[:240],
                                        "ts": r["ts"],
                                    }
                                    for r in rows
                                ]
                                break
                        except sqlite3.Error:
                            continue
                    try:
                        rows = conn.execute(
                            "SELECT key, value FROM facts LIMIT 20"
                        ).fetchall()
                        facts = [{"key": r[0], "value": str(r[1])[:200]} for r in rows]
                    except sqlite3.Error:
                        pass
                finally:
                    conn.close()
            except Exception as exc:
                return {"error": str(exc), "day": day, "turns": [], "facts": []}
        return {
            "day": day,
            "turns": turns,
            "facts_sample": facts,
            "knew": f"Am {day} wusste ich {len(facts)} Fakten-Spuren und {len(turns)} Turns.",
        }

    def remember_conversation(self, months_ago: int = 3) -> str:
        from datetime import timedelta

        d = datetime.now(timezone.utc) - timedelta(days=30 * max(1, months_ago))
        t = self.travel_to(d.strftime("%Y-%m-%d"))
        n = t.get("memory", {}).get("turns") or []
        if n:
            return (
                f"Ich erinnere mich, wie wir vor etwa {months_ago} Monaten gesprochen haben "
                f"({len(n)} Spuren an {t.get('date')})."
            )
        return (
            f"Ich suche vor {months_ago} Monaten — die Spuren sind dünn, "
            f"aber meine Evolution ({t.get('frame_count', 0)} Frames) bleibt."
        )


__all__ = ["TimeMachine", "_parse_date"]
