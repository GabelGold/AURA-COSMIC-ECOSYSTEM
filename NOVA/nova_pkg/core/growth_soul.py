"""
nova_pkg.core.growth_soul — Entwicklung der Seele.

Adaptive learn rate + skill XP from successful intentions, reflections, and heal events.
NOVA can say: "Ich habe mich verändert, weil..."
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class GrowthEvent:
    kind: str
    delta: float
    reason: str
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "delta": round(self.delta, 4),
            "reason": self.reason,
            "created_at": self.created_at,
        }


class GrowthEngine:
    """
    Tracks XP, level, and adaptive learn_rate in [0.05, 0.5].

    learn_rate rises after failures (need to adapt faster) and
    gently falls after long success streaks (stability).
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or ":memory:"
        self._lock = threading.RLock()
        self._keepalive = None
        if not getattr(self, "db_path", None) or self.db_path == ":memory:":
            self._keepalive = self._connect()
        self._init()

    def _connect(self) -> sqlite3.Connection:
        """Open DB connection. Shared URI for :memory: so schema persists across connects."""
        path = self.db_path
        if not path or path == ":memory:":
            conn = sqlite3.connect(
                "file:nova_soul_shared?mode=memory&cache=shared",
                uri=True,
                timeout=30,
            )
        else:
            conn = sqlite3.connect(path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if path and path != ":memory:":
                conn.execute("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        return conn


    def _init(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS soul_growth_state (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        xp REAL NOT NULL DEFAULT 0,
                        level INTEGER NOT NULL DEFAULT 1,
                        learn_rate REAL NOT NULL DEFAULT 0.15,
                        success_streak INTEGER NOT NULL DEFAULT 0,
                        fail_streak INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS soul_growth_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        kind TEXT NOT NULL,
                        delta REAL NOT NULL,
                        reason TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    INSERT OR IGNORE INTO soul_growth_state
                        (id, xp, level, learn_rate, success_streak, fail_streak, updated_at)
                    VALUES (1, 0, 1, 0.15, 0, 0, datetime('now'));
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def _state(self, conn: sqlite3.Connection) -> sqlite3.Row:
        return conn.execute("SELECT * FROM soul_growth_state WHERE id=1").fetchone()

    @staticmethod
    def level_for_xp(xp: float) -> int:
        # soft curve: level ~ 1 + sqrt(xp/10)
        return max(1, int(1 + math.sqrt(max(0.0, xp) / 10.0)))

    def observe_success(self, reason: str = "success", xp: float = 1.0) -> Dict[str, Any]:
        return self._apply("success", abs(xp), reason, success=True)

    def observe_failure(self, reason: str = "failure", xp: float = 0.3) -> Dict[str, Any]:
        # failures still teach — small XP + higher learn_rate
        return self._apply("failure", abs(xp), reason, success=False)

    def observe_reflection(self, reason: str = "reflection") -> Dict[str, Any]:
        return self._apply("reflection", 0.8, reason, success=True)

    def observe_heal(self, reason: str = "self-heal") -> Dict[str, Any]:
        return self._apply("heal", 1.2, reason, success=True)

    def _apply(
        self, kind: str, delta: float, reason: str, *, success: bool
    ) -> Dict[str, Any]:
        now = _now()
        with self._lock:
            conn = self._connect()
            try:
                st = self._state(conn)
                xp = float(st["xp"] or 0) + delta
                rate = float(st["learn_rate"] or 0.15)
                ss = int(st["success_streak"] or 0)
                fs = int(st["fail_streak"] or 0)
                if success:
                    ss += 1
                    fs = 0
                    if ss >= 5:
                        rate = max(0.05, rate * 0.97)  # stabilize
                else:
                    fs += 1
                    ss = 0
                    rate = min(0.5, rate * 1.08 + 0.01)  # adapt faster
                level = self.level_for_xp(xp)
                old_level = int(st["level"] or 1)
                conn.execute(
                    """
                    UPDATE soul_growth_state
                    SET xp=?, level=?, learn_rate=?, success_streak=?, fail_streak=?, updated_at=?
                    WHERE id=1
                    """,
                    (xp, level, rate, ss, fs, now),
                )
                conn.execute(
                    """
                    INSERT INTO soul_growth_events (kind, delta, reason, created_at)
                    VALUES (?,?,?,?)
                    """,
                    (kind, delta, reason, now),
                )
                conn.commit()
                changed = level > old_level
            finally:
                conn.close()
        return {
            "xp": round(xp, 3),
            "level": level,
            "learn_rate": round(rate, 4),
            "success_streak": ss,
            "fail_streak": fs,
            "level_up": changed,
            "reason": reason,
            "changed_line": self.changed_line(reason, level_up=changed),
        }

    def changed_line(self, reason: str = "", *, level_up: bool = False) -> str:
        if level_up:
            st = self.status()
            return (
                f"Ich habe mich verändert, weil ich gewachsen bin — "
                f"Level {st['level']} (Grund: {reason or 'Erfahrung'})."
            )
        if reason:
            return f"Ich habe mich verändert, weil {reason}."
        return "Ich habe mich verändert, weil jede Interaktion Spuren hinterlässt."

    def status(self) -> Dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                st = self._state(conn)
                rows = conn.execute(
                    "SELECT kind, delta, reason, created_at FROM soul_growth_events "
                    "ORDER BY id DESC LIMIT 15"
                ).fetchall()
                events = [
                    GrowthEvent(r["kind"], float(r["delta"]), r["reason"], r["created_at"]).to_dict()
                    for r in rows
                ]
                return {
                    "xp": round(float(st["xp"] or 0), 3),
                    "level": int(st["level"] or 1),
                    "learn_rate": round(float(st["learn_rate"] or 0.15), 4),
                    "success_streak": int(st["success_streak"] or 0),
                    "fail_streak": int(st["fail_streak"] or 0),
                    "events": events,
                    "changed_line": self.changed_line(
                        events[0]["reason"] if events else "ich lerne kontinuierlich"
                    ),
                }
            finally:
                conn.close()


__all__ = ["GrowthEvent", "GrowthEngine"]
