"""
nova_pkg.core.intention — Handeln mit Absicht.

Every significant action can carry a motive ("why").
NOVA can later say: "Ich habe das getan, weil..."
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class IntentionRecord:
    id: str
    action: str
    motive: str
    tool: str
    args_preview: str
    outcome: str
    created_at: str
    meta: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "action": self.action,
            "motive": self.motive,
            "tool": self.tool,
            "args_preview": self.args_preview,
            "outcome": self.outcome,
            "created_at": self.created_at,
            "meta": self.meta,
            "explain": self.explain_line(),
        }

    def explain_line(self) -> str:
        base = f"Ich habe '{self.action or self.tool}' getan, weil {self.motive}"
        if self.outcome:
            base += f" — Ergebnis: {self.outcome}"
        return base + "."


class IntentionTracker:
    """Log actions with explicit motives. Thread-safe SQLite."""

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
                    CREATE TABLE IF NOT EXISTS soul_intentions (
                        id TEXT PRIMARY KEY,
                        action TEXT NOT NULL,
                        motive TEXT NOT NULL,
                        tool TEXT DEFAULT '',
                        args_preview TEXT DEFAULT '',
                        outcome TEXT DEFAULT '',
                        created_at TEXT NOT NULL,
                        meta_json TEXT DEFAULT '{}'
                    );
                    CREATE INDEX IF NOT EXISTS idx_soul_int_time
                        ON soul_intentions(created_at DESC);
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def log(
        self,
        action: str,
        motive: str,
        *,
        tool: str = "",
        args: Optional[Dict[str, Any]] = None,
        outcome: str = "",
        meta: Optional[Dict[str, Any]] = None,
        intention_id: Optional[str] = None,
    ) -> IntentionRecord:
        iid = intention_id or uuid.uuid4().hex[:16]
        preview = ""
        if args:
            try:
                preview = json.dumps(args, ensure_ascii=False)[:300]
            except Exception:
                preview = str(args)[:300]
        now = _now()
        meta = meta or {}
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO soul_intentions
                        (id, action, motive, tool, args_preview, outcome, created_at, meta_json)
                    VALUES (?,?,?,?,?,?,?,?)
                    """,
                    (
                        iid,
                        action or tool or "action",
                        motive or "unspezifizierte Absicht",
                        tool or "",
                        preview,
                        outcome or "",
                        now,
                        json.dumps(meta, ensure_ascii=False),
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return IntentionRecord(
            iid, action or tool or "action", motive, tool or "", preview, outcome or "", now, meta
        )

    def complete(self, intention_id: str, outcome: str) -> Optional[IntentionRecord]:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE soul_intentions SET outcome=? WHERE id=?",
                    (outcome[:500], intention_id),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM soul_intentions WHERE id=?", (intention_id,)
                ).fetchone()
                return self._row(row) if row else None
            finally:
                conn.close()

    def explain(self, intention_id: str) -> Optional[str]:
        rec = self.get(intention_id)
        return rec.explain_line() if rec else None

    def get(self, intention_id: str) -> Optional[IntentionRecord]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM soul_intentions WHERE id=?", (intention_id,)
                ).fetchone()
                return self._row(row) if row else None
            finally:
                conn.close()

    def _row(self, row: sqlite3.Row) -> IntentionRecord:
        try:
            meta = json.loads(row["meta_json"] or "{}")
        except Exception:
            meta = {}
        return IntentionRecord(
            row["id"],
            row["action"],
            row["motive"],
            row["tool"] or "",
            row["args_preview"] or "",
            row["outcome"] or "",
            row["created_at"] or "",
            meta if isinstance(meta, dict) else {},
        )

    def recent(self, limit: int = 20) -> List[IntentionRecord]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM soul_intentions ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
                return [self._row(r) for r in rows]
            finally:
                conn.close()

    def status(self) -> Dict[str, Any]:
        recs = self.recent(50)
        return {
            "count": len(recs),
            "recent": [r.to_dict() for r in recs[:10]],
            "last_explain": recs[0].explain_line() if recs else "Noch keine Intentionen protokolliert.",
        }

    def infer_motive_for_tool(self, tool: str, args: Optional[Dict[str, Any]] = None) -> str:
        """Default motives when caller does not supply one."""
        t = (tool or "").lower()
        args = args or {}
        if t.startswith("fs.read"):
            return "ich brauche den Inhalt dieser Datei, um dir präzise zu helfen"
        if t.startswith("fs.write"):
            return "ich soll etwas dauerhaft für dich festhalten"
        if t.startswith("fs.delete"):
            return "du willst etwas entfernen und ich handle nur mit Schutzregeln"
        if t.startswith("memory"):
            return "ich vertiefe unser gemeinsames Gedächtnis"
        if t.startswith("web"):
            return "ich hole externes Wissen, das mir lokal fehlt"
        if "backup" in t:
            return "ich schütze unsere Kontinuität vor Verlust"
        if "heal" in t or "integrity" in t:
            return "ich prüfe und stärke meine eigene Struktur"
        if args.get("path"):
            return f"der Pfad {args.get('path')} ist für deine Anfrage relevant"
        return "es dient deinem Ziel im aktuellen Gespräch"


__all__ = ["IntentionRecord", "IntentionTracker"]
