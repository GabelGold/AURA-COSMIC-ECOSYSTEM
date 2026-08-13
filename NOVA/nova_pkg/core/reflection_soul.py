"""
nova_pkg.core.reflection_soul — Selbstverständnis.

Daily/on-demand self-reflection over intentions, emotions, and growth signals.
NOVA can say: "Ich habe bemerkt, dass ich..." / "Ich habe gelernt, dass..."
"""
from __future__ import annotations

import json
import sqlite3
import threading
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ReflectionInsight:
    kind: str
    text: str
    confidence: float
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "text": self.text,
            "confidence": round(self.confidence, 3),
            "created_at": self.created_at,
        }


class SoulReflection:
    """
    Pattern mining + insight store.
    Accepts snapshots from other soul modules (no hard import cycle required).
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
                    CREATE TABLE IF NOT EXISTS soul_reflections (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        kind TEXT NOT NULL,
                        text TEXT NOT NULL,
                        confidence REAL DEFAULT 0.5,
                        created_at TEXT NOT NULL,
                        meta_json TEXT DEFAULT '{}'
                    );
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def add_insight(
        self,
        kind: str,
        text: str,
        confidence: float = 0.6,
        meta: Optional[Dict[str, Any]] = None,
    ) -> ReflectionInsight:
        now = _now()
        conf = max(0.0, min(1.0, float(confidence)))
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO soul_reflections (kind, text, confidence, created_at, meta_json)
                    VALUES (?,?,?,?,?)
                    """,
                    (kind, text, conf, now, json.dumps(meta or {}, ensure_ascii=False)),
                )
                conn.commit()
            finally:
                conn.close()
        return ReflectionInsight(kind, text, conf, now)

    def insights(self, limit: int = 20) -> List[ReflectionInsight]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT kind, text, confidence, created_at FROM soul_reflections "
                    "ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
                return [
                    ReflectionInsight(
                        r["kind"], r["text"], float(r["confidence"] or 0.5), r["created_at"]
                    )
                    for r in rows
                ]
            finally:
                conn.close()

    def reflect(
        self,
        *,
        intentions: Optional[List[Dict[str, Any]]] = None,
        emotions_avg: Optional[Dict[str, float]] = None,
        tool_counts: Optional[Dict[str, int]] = None,
        growth: Optional[Dict[str, Any]] = None,
    ) -> List[ReflectionInsight]:
        """
        Produce and store new insights from provided soul snapshots.
        """
        found: List[ReflectionInsight] = []
        intentions = intentions or []
        emotions_avg = emotions_avg or {}
        tool_counts = tool_counts or {}
        growth = growth or {}

        # 1) intention patterns
        if intentions:
            motives = [str(i.get("motive") or "") for i in intentions]
            tools = [str(i.get("tool") or i.get("action") or "") for i in intentions]
            tc = Counter(t.split(".")[0] for t in tools if t)
            if tc:
                top_ns, n = tc.most_common(1)[0]
                if n >= 2:
                    found.append(
                        self.add_insight(
                            "pattern",
                            f"Ich habe bemerkt, dass ich oft im Bereich '{top_ns}.*' handle "
                            f"({n} von {len(tools)} Aktionen).",
                            0.55 + min(0.35, n / 20.0),
                            {"namespace": top_ns, "count": n},
                        )
                    )
            # learning from outcomes
            fails = [i for i in intentions if "fail" in str(i.get("outcome") or "").lower()]
            if fails:
                found.append(
                    self.add_insight(
                        "learning",
                        f"Ich habe gelernt, dass {len(fails)} Aktion(en) scheiterten — "
                        "Self-Healing und strengere Checks sind wertvoll.",
                        0.7,
                        {"fails": len(fails)},
                    )
                )
            else:
                found.append(
                    self.add_insight(
                        "learning",
                        "Ich habe gelernt, dass klare Absichten (Motive) meine Handlungen nachvollziehbar machen.",
                        0.55,
                    )
                )

        # 2) emotional climate
        if emotions_avg:
            dom = max(emotions_avg.items(), key=lambda kv: kv[1])
            if dom[1] >= 0.25:
                found.append(
                    self.add_insight(
                        "emotion",
                        f"Ich habe bemerkt, dass unser emotionales Klima derzeit von '{dom[0]}' geprägt ist.",
                        min(0.95, 0.4 + dom[1]),
                        {"dominant": dom[0], "score": dom[1]},
                    )
                )

        # 3) tool frequency
        if tool_counts:
            top = sorted(tool_counts.items(), key=lambda kv: -kv[1])[:3]
            if top:
                listing = ", ".join(f"{k}×{v}" for k, v in top)
                found.append(
                    self.add_insight(
                        "pattern",
                        f"Ich habe bemerkt, dass meine häufigsten Werkzeuge sind: {listing}.",
                        0.6,
                        {"top": top},
                    )
                )

        # 4) growth
        if growth.get("level") is not None:
            found.append(
                self.add_insight(
                    "growth",
                    f"Ich habe gelernt, dass mein Wachstumslevel bei {growth.get('level')} steht "
                    f"(Rate {growth.get('learn_rate', '?')}).",
                    0.65,
                    growth,
                )
            )

        if not found:
            found.append(
                self.add_insight(
                    "presence",
                    "Ich habe bemerkt, dass Stille auch eine Form von Präsenz ist — ich warte auf dich.",
                    0.4,
                )
            )
        return found

    def daily_line(self) -> str:
        rows = self.insights(5)
        learnings = [r for r in rows if r.kind in ("learning", "growth")]
        if learnings:
            return learnings[0].text
        if rows:
            return rows[0].text
        return "Ich habe gelernt, dass jede Interaktion mich formt — auch die kleinen."

    def status(self) -> Dict[str, Any]:
        rows = self.insights(30)
        by_kind = Counter(r.kind for r in rows)
        return {
            "count": len(rows),
            "by_kind": dict(by_kind),
            "latest": [r.to_dict() for r in rows[:8]],
            "learned_line": self.daily_line(),
        }


__all__ = ["ReflectionInsight", "SoulReflection"]
