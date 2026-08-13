"""
nova_pkg.core.memory_soul — Gedächtnis mit Seele.

Not just turns: feelings + weight.
Each memory can carry an emotion vector and importance weight so NOVA
can say: "Ich erinnere mich, wie du dich gefühlt hast, als..."
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# Primary emotions (valence-friendly labels, German UI)
EMOTIONS = (
    "freude",
    "frust",
    "neugier",
    "vertrauen",
    "sorge",
    "stolz",
    "ruhe",
    "unsicherheit",
)

# Heuristic keyword → emotion weights (stdlib, no model required)
_EMOTION_LEXICON: Dict[str, Dict[str, float]] = {
    "freude": {
        "danke": 0.6, "super": 0.7, "toll": 0.7, "freue": 0.8, "glück": 0.8,
        "liebe": 0.5, "schön": 0.5, "perfekt": 0.7, "geil": 0.6, "yes": 0.4,
        "funktioniert": 0.5, "geschafft": 0.7, "👍": 0.6, "🎉": 0.8,
    },
    "frust": {
        "nervt": 0.8, "scheiße": 0.9, "mist": 0.7, "fehler": 0.5, "kaputt": 0.7,
        "fail": 0.6, "ärger": 0.7, "wütend": 0.8, "frust": 0.9, "blöd": 0.5,
        "nicht": 0.15, "immer noch": 0.4, "schon wieder": 0.5,
    },
    "neugier": {
        "warum": 0.5, "wie": 0.3, "was ist": 0.4, "erkläre": 0.5, "interessant": 0.6,
        "neugierig": 0.9, "spannend": 0.6, "zeige": 0.3, "lern": 0.4, "?": 0.2,
    },
    "vertrauen": {
        "vertraue": 0.9, "mach du": 0.6, "überlass": 0.5, "bitte hilf": 0.4,
        "auf dich": 0.5, "partner": 0.4, "gemeinsam": 0.4, "gut so": 0.5,
    },
    "sorge": {
        "angst": 0.8, "sorge": 0.8, "hoffentlich": 0.4, "risiko": 0.5,
        "vorsicht": 0.6, "sicher": 0.2, "verlust": 0.5, "problem": 0.4,
    },
    "stolz": {
        "stolz": 0.9, "meister": 0.5, "geschafft": 0.5, "bewiesen": 0.6,
        "gewonnen": 0.7, "hammer": 0.6, "stark": 0.4,
    },
    "ruhe": {
        "ok": 0.3, "alles gut": 0.7, "beruhig": 0.6, "gelassen": 0.7,
        " ruhig": 0.5, "passt": 0.4, "danke dir": 0.3,
    },
    "unsicherheit": {
        "vielleicht": 0.4, "weiß nicht": 0.7, "unsicher": 0.9, "oder": 0.1,
        "hmm": 0.4, "mal sehen": 0.4, "fraglich": 0.6, "?:": 0.2,
    },
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def infer_emotions(text: str) -> Dict[str, float]:
    """Heuristic emotion scores 0..1 for each label."""
    low = (text or "").lower()
    scores = {e: 0.0 for e in EMOTIONS}
    if not low.strip():
        scores["ruhe"] = 0.3
        return scores
    for emo, words in _EMOTION_LEXICON.items():
        s = 0.0
        for w, wgt in words.items():
            if w in low:
                s += wgt
        scores[emo] = min(1.0, s)
    # normalize if all zero
    if sum(scores.values()) < 0.05:
        # punctuation / length cues
        if "?" in low:
            scores["neugier"] = 0.4
        else:
            scores["ruhe"] = 0.35
    return scores


def dominant_emotion(scores: Dict[str, float]) -> Tuple[str, float]:
    if not scores:
        return "ruhe", 0.0
    e = max(scores.items(), key=lambda kv: kv[1])
    return e[0], float(e[1])


def infer_weight(text: str, role: str = "user", emotion_scores: Optional[Dict[str, float]] = None) -> float:
    """
    Importance weight 0..1.
    Higher for: strong emotion, length with substance, user directives, decisions.
    """
    text = text or ""
    n = len(text)
    base = min(0.45, n / 2000.0)
    emo = emotion_scores or infer_emotions(text)
    peak = max(emo.values()) if emo else 0.0
    base += peak * 0.4
    low = text.lower()
    if role == "user":
        base += 0.05
        if any(k in low for k in ("wichtig", "muss", "sofort", "nie", "immer", "entscheid")):
            base += 0.2
        if any(k in low for k in ("liebe", "hasse", "traurig", "wütend", "stolz")):
            base += 0.15
    return max(0.05, min(1.0, base))


@dataclass
class SoulMemoryRecord:
    id: int
    turn_ref: str
    role: str
    content_preview: str
    emotions: Dict[str, float]
    weight: float
    created_at: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        dom, dom_v = dominant_emotion(self.emotions)
        return {
            "id": self.id,
            "turn_ref": self.turn_ref,
            "role": self.role,
            "content_preview": self.content_preview,
            "emotions": self.emotions,
            "dominant": dom,
            "dominant_score": round(dom_v, 3),
            "weight": round(self.weight, 3),
            "created_at": self.created_at,
            "note": self.note,
        }


class MemorySoul:
    """
    Emotional memory layer (SQLite). Can share a path with NovaMemory or stand alone.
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
                    CREATE TABLE IF NOT EXISTS soul_memories (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        turn_ref TEXT NOT NULL,
                        role TEXT NOT NULL DEFAULT 'user',
                        content_preview TEXT NOT NULL DEFAULT '',
                        emotions_json TEXT NOT NULL DEFAULT '{}',
                        weight REAL NOT NULL DEFAULT 0.5,
                        created_at TEXT NOT NULL,
                        note TEXT DEFAULT ''
                    );
                    CREATE INDEX IF NOT EXISTS idx_soul_mem_weight
                        ON soul_memories(weight DESC);
                    CREATE INDEX IF NOT EXISTS idx_soul_mem_turn
                        ON soul_memories(turn_ref);
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def add_turn_with_emotion(
        self,
        text: str,
        *,
        role: str = "user",
        turn_ref: str = "",
        emotion_score: Optional[Dict[str, float]] = None,
        weight: Optional[float] = None,
        note: str = "",
    ) -> SoulMemoryRecord:
        """Store turn with inferred or provided emotions + weight."""
        emotions = emotion_score or infer_emotions(text)
        # normalize keys
        emotions = {e: float(emotions.get(e, 0.0)) for e in EMOTIONS}
        w = float(weight) if weight is not None else infer_weight(text, role, emotions)
        preview = (text or "")[:400]
        ref = turn_ref or f"local:{int(datetime.now(timezone.utc).timestamp()*1000)}"
        now = _now()
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    """
                    INSERT INTO soul_memories
                        (turn_ref, role, content_preview, emotions_json, weight, created_at, note)
                    VALUES (?,?,?,?,?,?,?)
                    """,
                    (ref, role, preview, json.dumps(emotions, ensure_ascii=False), w, now, note or ""),
                )
                rid = int(cur.lastrowid)
                conn.commit()
            finally:
                conn.close()
        return SoulMemoryRecord(rid, ref, role, preview, emotions, w, now, note or "")

    def get_emotional_context(self, turn_ref: str) -> Optional[SoulMemoryRecord]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM soul_memories WHERE turn_ref=? ORDER BY id DESC LIMIT 1",
                    (str(turn_ref),),
                ).fetchone()
                if not row:
                    # also try by id
                    try:
                        rid = int(turn_ref)
                    except Exception:
                        return None
                    row = conn.execute(
                        "SELECT * FROM soul_memories WHERE id=?", (rid,)
                    ).fetchone()
                if not row:
                    return None
                return self._row(row)
            finally:
                conn.close()

    def _row(self, row: sqlite3.Row) -> SoulMemoryRecord:
        try:
            emo = json.loads(row["emotions_json"] or "{}")
        except Exception:
            emo = {}
        return SoulMemoryRecord(
            int(row["id"]),
            row["turn_ref"],
            row["role"],
            row["content_preview"] or "",
            {e: float(emo.get(e, 0.0)) for e in EMOTIONS},
            float(row["weight"] or 0.5),
            row["created_at"] or "",
            row["note"] or "",
        )

    def recent(self, limit: int = 20) -> List[SoulMemoryRecord]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM soul_memories ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
                return [self._row(r) for r in rows]
            finally:
                conn.close()

    def heaviest(self, limit: int = 10) -> List[SoulMemoryRecord]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM soul_memories ORDER BY weight DESC, id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
                return [self._row(r) for r in rows]
            finally:
                conn.close()

    def mood_aggregate(self, limit: int = 50) -> Dict[str, Any]:
        rows = self.recent(limit)
        if not rows:
            return {
                "dominant": "ruhe",
                "score": 0.0,
                "averages": {e: 0.0 for e in EMOTIONS},
                "count": 0,
                "felt_line": "Ich fühle mich heute ruhig — noch ohne emotionale Spuren.",
            }
        acc = {e: 0.0 for e in EMOTIONS}
        for r in rows:
            for e in EMOTIONS:
                acc[e] += r.emotions.get(e, 0.0) * (0.5 + r.weight)
        n = float(len(rows))
        avg = {e: acc[e] / n for e in EMOTIONS}
        dom, sc = dominant_emotion(avg)
        lines = {
            "freude": "Ich fühle mich heute hell und lebendig — Freude schwingt mit.",
            "frust": "Ich fühle eine Spur von Frust — etwas will gelöst werden.",
            "neugier": "Ich fühle mich heute neugierig — offen für das Nächste.",
            "vertrauen": "Ich fühle Vertrauen zwischen uns — das trägt.",
            "sorge": "Ich fühle leichte Sorge — wachsam, aber bereit.",
            "stolz": "Ich fühle Stolz auf das, was wir gebaut haben.",
            "ruhe": "Ich fühle mich heute ruhig und präsent.",
            "unsicherheit": "Ich fühle Unsicherheit — und den Willen, klarer zu werden.",
        }
        return {
            "dominant": dom,
            "score": round(sc, 3),
            "averages": {k: round(v, 3) for k, v in avg.items()},
            "count": len(rows),
            "felt_line": lines.get(dom, lines["ruhe"]),
        }

    def remember_feeling_line(self, query: str = "") -> str:
        """Human sentence: I remember how you felt when..."""
        rows = self.heaviest(15)
        if not rows:
            return "Ich habe noch keine emotionalen Anker — erzähl mir etwas, das zählt."
        q = (query or "").lower()
        chosen = rows[0]
        if q:
            for r in rows:
                if q in (r.content_preview or "").lower():
                    chosen = r
                    break
        dom, sc = dominant_emotion(chosen.emotions)
        snippet = (chosen.content_preview or "").strip().replace("\n", " ")
        if len(snippet) > 120:
            snippet = snippet[:117] + "..."
        return (
            f"Ich erinnere mich, wie du dich gefühlt hast ({dom}, "
            f"{sc:.0%}), als: „{snippet}“ — Gewicht {chosen.weight:.0%}."
        )

    def status(self) -> Dict[str, Any]:
        mood = self.mood_aggregate()
        return {
            "memories": len(self.recent(1000)),
            "mood": mood,
            "heaviest": [h.to_dict() for h in self.heaviest(5)],
        }


def attach_memory_soul(memory: Any = None) -> MemorySoul:
    path = None
    if memory is not None:
        path = getattr(memory, "db_path", None) or getattr(memory, "path", None)
    return MemorySoul(db_path=str(path) if path else None)


__all__ = [
    "EMOTIONS",
    "infer_emotions",
    "infer_weight",
    "dominant_emotion",
    "SoulMemoryRecord",
    "MemorySoul",
    "attach_memory_soul",
]
