"""
nova_pkg.core.memory_tiers — hot / warm / cold / archive memory tiering.

Scales conversational memory beyond "everything is equally urgent".
Tracks access, migrates by age + frequency, never deletes without archive mark.

Tiers
-----
HOT      : last N hours or high access — always in prompt window
WARM     : recent but not hot — full text, lower priority
COLD     : older — summary preferred, full text on demand
ARCHIVE  : frozen — listed only on explicit request

This module owns a small SQLite side-table (memory_tiers) that can attach
to any NovaMemory db_path or stand alone for tests.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


class Tier(str, Enum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    ARCHIVE = "archive"


# Default thresholds (seconds since last access / age)
DEFAULT_POLICY = {
    "hot_max_age_s": 6 * 3600,       # 6h
    "warm_max_age_s": 7 * 24 * 3600,  # 7d
    "cold_max_age_s": 90 * 24 * 3600,  # 90d
    "hot_min_access": 3,              # promote to hot if accessed this often in window
    "hot_capacity": 200,              # max hot items
    "warm_capacity": 2000,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_ts(ts: str) -> float:
    if not ts:
        return 0.0
    try:
        # support Z and offsets
        t = ts.replace("Z", "+00:00")
        return datetime.fromisoformat(t).timestamp()
    except Exception:
        try:
            return float(ts)
        except Exception:
            return 0.0


@dataclass
class TierItem:
    source: str  # e.g. "turn"
    source_id: str
    tier: Tier
    access_count: int
    last_access: str
    created_at: str
    summary: str = ""
    size_bytes: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "source_id": self.source_id,
            "tier": self.tier.value if isinstance(self.tier, Tier) else self.tier,
            "access_count": self.access_count,
            "last_access": self.last_access,
            "created_at": self.created_at,
            "summary": self.summary,
            "size_bytes": self.size_bytes,
        }


class MemoryTier:
    """
    Side-car tier index. Thread-safe. stdlib sqlite3 only.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        policy: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.db_path = db_path or ":memory:"
        self.policy = {**DEFAULT_POLICY, **(policy or {})}
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS memory_tiers (
                        source TEXT NOT NULL,
                        source_id TEXT NOT NULL,
                        tier TEXT NOT NULL DEFAULT 'hot',
                        access_count INTEGER NOT NULL DEFAULT 0,
                        last_access TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        summary TEXT DEFAULT '',
                        size_bytes INTEGER DEFAULT 0,
                        meta_json TEXT DEFAULT '{}',
                        PRIMARY KEY (source, source_id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_mt_tier ON memory_tiers(tier);
                    CREATE INDEX IF NOT EXISTS idx_mt_last ON memory_tiers(last_access);
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def register(
        self,
        source: str,
        source_id: str,
        *,
        size_bytes: int = 0,
        summary: str = "",
        tier: Tier = Tier.HOT,
        created_at: Optional[str] = None,
    ) -> None:
        """Register or refresh an item (idempotent upsert)."""
        now = _now_iso()
        created = created_at or now
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO memory_tiers
                        (source, source_id, tier, access_count, last_access,
                         created_at, summary, size_bytes)
                    VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(source, source_id) DO UPDATE SET
                        size_bytes=excluded.size_bytes,
                        summary=CASE WHEN excluded.summary!='' THEN excluded.summary
                                     ELSE memory_tiers.summary END
                    """,
                    (
                        source,
                        str(source_id),
                        tier.value,
                        0,
                        now,
                        created,
                        summary or "",
                        int(size_bytes or 0),
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def touch(self, source: str, source_id: str) -> TierItem:
        """Record access; may promote cold/warm → hot."""
        now = _now_iso()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM memory_tiers WHERE source=? AND source_id=?",
                    (source, str(source_id)),
                ).fetchone()
                if not row:
                    conn.execute(
                        """
                        INSERT INTO memory_tiers
                            (source, source_id, tier, access_count, last_access, created_at)
                        VALUES (?,?,?,?,?,?)
                        """,
                        (source, str(source_id), Tier.HOT.value, 1, now, now),
                    )
                    conn.commit()
                    return TierItem(source, str(source_id), Tier.HOT, 1, now, now)
                ac = int(row["access_count"] or 0) + 1
                tier = Tier(row["tier"] or "warm")
                # promote frequently accessed cold items
                if tier in (Tier.COLD, Tier.WARM) and ac >= int(self.policy["hot_min_access"]):
                    tier = Tier.HOT
                elif tier == Tier.ARCHIVE and ac >= int(self.policy["hot_min_access"]) * 2:
                    tier = Tier.WARM
                conn.execute(
                    """
                    UPDATE memory_tiers
                    SET access_count=?, last_access=?, tier=?
                    WHERE source=? AND source_id=?
                    """,
                    (ac, now, tier.value, source, str(source_id)),
                )
                conn.commit()
                return TierItem(
                    source,
                    str(source_id),
                    tier,
                    ac,
                    now,
                    row["created_at"] or now,
                    row["summary"] or "",
                    int(row["size_bytes"] or 0),
                )
            finally:
                conn.close()

    def get(self, source: str, source_id: str) -> Optional[TierItem]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM memory_tiers WHERE source=? AND source_id=?",
                    (source, str(source_id)),
                ).fetchone()
                if not row:
                    return None
                return TierItem(
                    row["source"],
                    row["source_id"],
                    Tier(row["tier"]),
                    int(row["access_count"] or 0),
                    row["last_access"] or "",
                    row["created_at"] or "",
                    row["summary"] or "",
                    int(row["size_bytes"] or 0),
                )
            finally:
                conn.close()

    def list_tier(self, tier: Tier, limit: int = 100) -> List[TierItem]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM memory_tiers WHERE tier=?
                    ORDER BY last_access DESC LIMIT ?
                    """,
                    (tier.value, int(limit)),
                ).fetchall()
                return [
                    TierItem(
                        r["source"],
                        r["source_id"],
                        Tier(r["tier"]),
                        int(r["access_count"] or 0),
                        r["last_access"] or "",
                        r["created_at"] or "",
                        r["summary"] or "",
                        int(r["size_bytes"] or 0),
                    )
                    for r in rows
                ]
            finally:
                conn.close()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                out: Dict[str, Any] = {"by_tier": {}, "total": 0, "size_bytes": 0}
                for t in Tier:
                    row = conn.execute(
                        "SELECT COUNT(*), COALESCE(SUM(size_bytes),0) FROM memory_tiers WHERE tier=?",
                        (t.value,),
                    ).fetchone()
                    c, s = int(row[0] or 0), int(row[1] or 0)
                    out["by_tier"][t.value] = {"count": c, "size_bytes": s}
                    out["total"] += c
                    out["size_bytes"] += s
                return out
            finally:
                conn.close()

    def migrate(self, now: Optional[float] = None) -> Dict[str, int]:
        """
        Automatic tier migration based on policy.

        Returns counts of transitions: hot_to_warm, warm_to_cold, cold_to_archive, promoted.
        """
        now_ts = now if now is not None else time.time()
        moves = {
            "hot_to_warm": 0,
            "warm_to_cold": 0,
            "cold_to_archive": 0,
            "promoted": 0,
            "unchanged": 0,
        }
        hot_max = float(self.policy["hot_max_age_s"])
        warm_max = float(self.policy["warm_max_age_s"])
        cold_max = float(self.policy["cold_max_age_s"])

        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT * FROM memory_tiers").fetchall()
                for r in rows:
                    tier = Tier(r["tier"] or "warm")
                    if tier == Tier.ARCHIVE:
                        moves["unchanged"] += 1
                        continue
                    last = _parse_ts(r["last_access"] or r["created_at"] or "")
                    age = max(0.0, now_ts - last)
                    new_tier = tier
                    if age > cold_max:
                        new_tier = Tier.ARCHIVE
                    elif age > warm_max:
                        new_tier = Tier.COLD
                    elif age > hot_max:
                        new_tier = Tier.WARM
                    else:
                        # recent access keeps/promotes hot if enough hits
                        if int(r["access_count"] or 0) >= int(self.policy["hot_min_access"]):
                            new_tier = Tier.HOT
                        else:
                            new_tier = Tier.WARM if age > hot_max / 2 else Tier.HOT

                    if new_tier == tier:
                        moves["unchanged"] += 1
                        continue
                    # classify transition
                    order = [Tier.HOT, Tier.WARM, Tier.COLD, Tier.ARCHIVE]
                    if order.index(new_tier) > order.index(tier):
                        key = f"{tier.value}_to_{new_tier.value}"
                        if key in moves:
                            moves[key] += 1
                        elif tier == Tier.HOT and new_tier == Tier.WARM:
                            moves["hot_to_warm"] += 1
                        elif tier == Tier.WARM and new_tier == Tier.COLD:
                            moves["warm_to_cold"] += 1
                        elif tier == Tier.COLD and new_tier == Tier.ARCHIVE:
                            moves["cold_to_archive"] += 1
                        else:
                            moves["hot_to_warm"] += 1  # generic demotion bucket
                    else:
                        moves["promoted"] += 1
                    conn.execute(
                        "UPDATE memory_tiers SET tier=? WHERE source=? AND source_id=?",
                        (new_tier.value, r["source"], r["source_id"]),
                    )
                # enforce hot capacity: demote oldest excess hot → warm
                hot_cap = int(self.policy["hot_capacity"])
                hot_rows = conn.execute(
                    "SELECT source, source_id FROM memory_tiers WHERE tier=? ORDER BY last_access ASC",
                    (Tier.HOT.value,),
                ).fetchall()
                if len(hot_rows) > hot_cap:
                    excess = hot_rows[: len(hot_rows) - hot_cap]
                    for er in excess:
                        conn.execute(
                            "UPDATE memory_tiers SET tier=? WHERE source=? AND source_id=?",
                            (Tier.WARM.value, er["source"], er["source_id"]),
                        )
                        moves["hot_to_warm"] += 1
                conn.commit()
            finally:
                conn.close()
        return moves

    def prompt_ids(
        self,
        source: str = "turn",
        *,
        include_hot: bool = True,
        include_warm: bool = True,
        include_cold_summaries: bool = True,
        limit_hot: int = 50,
        limit_warm: int = 30,
        limit_cold: int = 20,
    ) -> Dict[str, List[str]]:
        """IDs suitable for building a layered prompt context."""
        out: Dict[str, List[str]] = {"hot": [], "warm": [], "cold": [], "archive": []}
        if include_hot:
            out["hot"] = [i.source_id for i in self.list_tier(Tier.HOT, limit_hot) if i.source == source]
        if include_warm:
            out["warm"] = [i.source_id for i in self.list_tier(Tier.WARM, limit_warm) if i.source == source]
        if include_cold_summaries:
            out["cold"] = [i.source_id for i in self.list_tier(Tier.COLD, limit_cold) if i.source == source]
        return out

    def set_summary(self, source: str, source_id: str, summary: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE memory_tiers SET summary=? WHERE source=? AND source_id=?",
                    (summary[:4000], source, str(source_id)),
                )
                conn.commit()
            finally:
                conn.close()


def attach_to_memory_db(memory: Any, policy: Optional[Dict[str, Any]] = None) -> MemoryTier:
    """
    Attach MemoryTier to an existing NovaMemory instance (shares db_path if possible).
    """
    path = getattr(memory, "db_path", None) or getattr(memory, "path", None)
    if path is None:
        return MemoryTier(policy=policy)
    return MemoryTier(db_path=str(path), policy=policy)


__all__ = [
    "Tier",
    "TierItem",
    "MemoryTier",
    "DEFAULT_POLICY",
    "attach_to_memory_db",
]
