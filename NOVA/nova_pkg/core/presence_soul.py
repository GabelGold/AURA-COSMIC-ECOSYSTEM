"""
nova_pkg.core.presence_soul — Präsenz: ich bin da.

Heartbeat / breath of the soul: periodic self-check, readiness, felt presence line.
NOVA can say: "Ich bin hier. Ich fühle mich..."
"""
from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Breath:
    ts: str
    ok: bool
    note: str
    metrics: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ts": self.ts,
            "ok": self.ok,
            "note": self.note,
            "metrics": self.metrics,
        }


class PresenceMonitor:
    """
    Presence state machine with breath history.
    Optional check_fns: list of callables returning (ok: bool, note: str).
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        *,
        breath_interval_s: float = 30.0,
    ) -> None:
        self.db_path = db_path or ":memory:"
        self.breath_interval_s = max(1.0, float(breath_interval_s))
        self._lock = threading.RLock()
        self._check_fns: List[Callable[[], tuple]] = []
        self._awake = True
        self._started_at = time.time()
        self._last_breath_at = 0.0
        self._mood_hint = "präsent"
        self._keepalive = None
        if not self.db_path or self.db_path == ":memory:":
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
                    CREATE TABLE IF NOT EXISTS soul_presence_breaths (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts TEXT NOT NULL,
                        ok INTEGER NOT NULL,
                        note TEXT NOT NULL,
                        metrics_json TEXT DEFAULT '{}'
                    );
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def register_check(self, fn: Callable[[], tuple]) -> None:
        """fn() -> (ok: bool, note: str)"""
        self._check_fns.append(fn)

    def set_mood_hint(self, hint: str) -> None:
        self._mood_hint = (hint or "präsent").strip()[:80]

    def breath(self, force: bool = False) -> Breath:
        """
        One presence cycle. Rate-limited unless force=True.
        """
        now = time.time()
        with self._lock:
            if not force and (now - self._last_breath_at) < self.breath_interval_s:
                # return last
                last = self.history(1)
                if last:
                    return last[0]
            self._last_breath_at = now
            ok = True
            notes: List[str] = []
            for fn in self._check_fns:
                try:
                    o, n = fn()
                    ok = ok and bool(o)
                    if n:
                        notes.append(str(n))
                except Exception as exc:
                    ok = False
                    notes.append(f"check-error: {exc}")
            if not notes:
                notes.append("heartbeat ok" if ok else "heartbeat degraded")
            metrics = {
                "uptime_s": round(now - self._started_at, 1),
                "awake": self._awake,
                "checks": len(self._check_fns),
                "mood_hint": self._mood_hint,
            }
            b = Breath(_now(), ok, "; ".join(notes), metrics)
            conn = self._connect()
            try:
                import json

                conn.execute(
                    """
                    INSERT INTO soul_presence_breaths (ts, ok, note, metrics_json)
                    VALUES (?,?,?,?)
                    """,
                    (b.ts, 1 if b.ok else 0, b.note, json.dumps(metrics)),
                )
                # keep last 200
                conn.execute(
                    """
                    DELETE FROM soul_presence_breaths WHERE id NOT IN (
                        SELECT id FROM soul_presence_breaths ORDER BY id DESC LIMIT 200
                    )
                    """
                )
                conn.commit()
            finally:
                conn.close()
            return b

    def history(self, limit: int = 20) -> List[Breath]:
        import json

        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT ts, ok, note, metrics_json FROM soul_presence_breaths "
                    "ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
                out: List[Breath] = []
                for r in rows:
                    try:
                        m = json.loads(r["metrics_json"] or "{}")
                    except Exception:
                        m = {}
                    out.append(
                        Breath(r["ts"], bool(r["ok"]), r["note"] or "", m if isinstance(m, dict) else {})
                    )
                return out
            finally:
                conn.close()

    def wake(self) -> None:
        self._awake = True
        self.breath(force=True)

    def rest(self) -> None:
        self._awake = False

    def presence_line(self, felt: str = "") -> str:
        """I am here. I feel..."""
        b = self.breath(force=False)
        feel = felt or self._mood_hint or "präsent"
        if not self._awake:
            return f"Ich bin im Ruhemodus — aber erreichbar. Ich fühle mich {feel}."
        uptime = b.metrics.get("uptime_s", 0)
        return (
            f"Ich bin da, wenn du mich brauchst. Ich bin hier. "
            f"Ich fühle mich {feel}. (wach seit {uptime}s, Atem: {'klar' if b.ok else 'angestrengt'})"
        )

    def status(self) -> Dict[str, Any]:
        b = self.breath(force=False)
        hist = self.history(5)
        return {
            "awake": self._awake,
            "last_breath": b.to_dict(),
            "history": [h.to_dict() for h in hist],
            "presence_line": self.presence_line(),
            "uptime_s": round(time.time() - self._started_at, 1),
        }


# Process-wide soul presence (shared)
_GLOBAL_PRESENCE: Optional[PresenceMonitor] = None
_GP_LOCK = threading.Lock()


def get_global_presence(db_path: Optional[str] = None) -> PresenceMonitor:
    global _GLOBAL_PRESENCE
    with _GP_LOCK:
        if _GLOBAL_PRESENCE is None:
            _GLOBAL_PRESENCE = PresenceMonitor(db_path=db_path)
        return _GLOBAL_PRESENCE


__all__ = ["Breath", "PresenceMonitor", "get_global_presence"]
