"""
nova_pkg.features.memory_tools — extracted capability tools (memory.*).

P5/P8 extract. Bodies are verbatim from the monolith. Free names
(helpers, constants) are hydrated from monolith at import via `_hydrate()`.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Set

from nova_pkg.core.types import (
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)
from nova_pkg.core.tools_base import CapabilityTool, MemoryBackedTool
from nova_pkg.features.pathutil import cap_resolve_path, cap_truncate

_cap_resolve_path = cap_resolve_path
_cap_truncate = cap_truncate
_MemoryBackedTool = MemoryBackedTool


def _hydrate() -> None:
    """Selective hydrate: only free names referenced in this module (AST)."""
    from nova_pkg.core.mono_lazy import selective_hydrate
    selective_hydrate(globals(), module_file=__file__)


_hydrate()


class MemorySearchTool(_MemoryBackedTool):
    """NOVA kann ihr eigenes Memory durchsuchen — wichtig gegen Halluzinationen.
    Nutzt SQLite FTS5 für blitzschnelle Volltextsuche (Fallback: LIKE)."""
    name = "memory.search"
    description = "Volltextsuche in Turns, Facts und Documents."
    risk = CAP_RISK_LOW
    args_schema = {"query": "Suchbegriff", "limit": "default 20"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        q = args.get("query", "").strip()
        if not q:
            return CapResult(False, error="query fehlt")
        try:
            n = int(args.get("limit", 20))
        except (TypeError, ValueError):
            n = 20
        like = "%" + q + "%"
        # FTS5-Volltextsuche bei Turns (10-100x schneller bei großer Memory)
        turn_hits = self.memory.fts_search(q, n)
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                f_rows = conn.execute(
                    "SELECT key, value, priority, updated_at FROM facts "
                    "WHERE key LIKE ? COLLATE NOCASE OR value LIKE ? COLLATE NOCASE",
                    (like, like),
                ).fetchall()
                d_rows = conn.execute(
                    "SELECT id, kind, betreff, absender, status, ingested_at "
                    "FROM documents WHERE betreff LIKE ? OR absender LIKE ? "
                    "OR summary LIKE ? OR full_text LIKE ? LIMIT ?",
                    (like, like, like, like, n),
                ).fetchall()
            finally:
                conn.close()
        hits = {
            "turns": turn_hits,
            "facts": [dict(r) for r in f_rows],
            "documents": [dict(r) for r in d_rows],
        }
        total = sum(len(v) for v in hits.values())
        return CapResult(True, output=hits,
                         summary=str(total) + " Treffer für '" + q + "' (" +
                                 str(len(turn_hits)) + " Turns, " +
                                 str(len(f_rows)) + " Facts, " +
                                 str(len(d_rows)) + " Briefe)")

class MemoryHybridSearchTool(_MemoryBackedTool):
    """Mem0-Pattern: kombiniert FTS5-Volltextsuche, Fact-Match,
    Document-Match UND Knowledge-Graph-Entity-Lookup in EINEM Call.
    Liefert nicht nur Liste sondern Ranked-Set mit Source-Tag.
    2026-05-31 Runde 52."""
    name = "memory.hybrid_search"
    description = ("Hybrid Search: FTS + Facts + Documents + Graph-Entities "
                   "in einem Call. Liefert ranked Results mit source-Tag.")
    risk = CAP_RISK_LOW
    args_schema = {"query": "Suchbegriff", "limit": "default 15"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        q = (args.get("query") or "").strip()
        if not q:
            return CapResult(False, error="query fehlt")
        try:
            n = max(3, min(50, int(args.get("limit", 15))))
        except Exception:
            n = 15
        like = "%" + q + "%"
        results: List[Dict[str, Any]] = []
        # 2026-05-31 Runde 53 Fix: fts_search nimmt selbst self._lock —
        # `threading.Lock` ist NICHT reentrant → Deadlock wenn wir hier
        # auch lock holen. FTS-Call zuerst OUTSIDE lock, dann eigenes
        # lock für andere queries.
        try:
            turn_hits = self.memory.fts_search(q, n)
            for h in turn_hits:
                results.append({
                    "source": "turn",
                    "score": 1.0,
                    "id": h.get("id"),
                    "role": h.get("role", ""),
                    "snippet": (h.get("content") or "")[:200],
                    "timestamp": h.get("timestamp", ""),
                })
        except Exception:
            pass

        with self.memory._lock:
            conn = self.memory._connect()
            try:
                # 1. FTS5 turns — wurde bereits oben OUTSIDE lock ausgeführt
                pass
                # 2. Facts (key + value match)
                try:
                    f_rows = conn.execute(
                        "SELECT key, value, priority, updated_at FROM facts "
                        "WHERE key LIKE ? COLLATE NOCASE "
                        "OR value LIKE ? COLLATE NOCASE LIMIT ?",
                        (like, like, n)).fetchall()
                    for r in f_rows:
                        # HIGH-Priority Facts kriegen score 0.95
                        prio = (r["priority"] or "MEDIUM").upper()
                        score = 0.95 if prio == "HIGH" else (
                            0.85 if prio == "MEDIUM" else 0.70)
                        results.append({
                            "source": "fact",
                            "score": score,
                            "key": r["key"],
                            "value": (r["value"] or "")[:200],
                            "priority": prio,
                            "updated_at": r["updated_at"],
                        })
                except Exception:
                    pass
                # 3. Documents (Briefe)
                try:
                    d_rows = conn.execute(
                        "SELECT id, kind, betreff, absender, status, "
                        "ingested_at, summary FROM documents "
                        "WHERE betreff LIKE ? OR absender LIKE ? "
                        "OR summary LIKE ? OR full_text LIKE ? "
                        "ORDER BY id DESC LIMIT ?",
                        (like, like, like, like, n)).fetchall()
                    for r in d_rows:
                        results.append({
                            "source": "document",
                            "score": 0.80,
                            "id": r["id"],
                            "kind": r["kind"],
                            "betreff": r["betreff"],
                            "absender": r["absender"],
                            "status": r["status"],
                            "snippet": (r["summary"] or "")[:200],
                        })
                except Exception:
                    pass
                # 4. Graph-Entities
                try:
                    e_rows = conn.execute(
                        "SELECT name, type, mentions, last_seen "
                        "FROM entities WHERE name LIKE ? COLLATE NOCASE "
                        "ORDER BY mentions DESC LIMIT ?",
                        (like, n)).fetchall()
                    for r in e_rows:
                        # Mehr Mentions = höhere Relevanz
                        m = int(r["mentions"] or 0)
                        score = min(0.95, 0.6 + min(0.35, m * 0.01))
                        results.append({
                            "source": "entity",
                            "score": score,
                            "name": r["name"],
                            "type": r["type"],
                            "mentions": m,
                            "last_seen": r["last_seen"],
                        })
                except Exception:
                    pass
                # 5. Observations (ergänzend, niedrigere Priorität)
                try:
                    o_rows = conn.execute(
                        "SELECT kind, content, timestamp FROM observations "
                        "WHERE content LIKE ? COLLATE NOCASE "
                        "ORDER BY id DESC LIMIT ?", (like, max(3, n // 3))
                    ).fetchall()
                    for r in o_rows:
                        results.append({
                            "source": "observation",
                            "score": 0.55,
                            "kind": r["kind"],
                            "snippet": (r["content"] or "")[:200],
                            "timestamp": r["timestamp"],
                        })
                except Exception:
                    pass
            finally:
                conn.close()
        # Rank by score, limit to n*1.5 (kleiner Buffer für variety)
        results.sort(key=lambda x: -x.get("score", 0))
        results = results[:int(n * 1.5)]
        # Bucket-Count pro source für Summary
        buckets: Dict[str, int] = {}
        for r in results:
            s = r.get("source", "?")
            buckets[s] = buckets.get(s, 0) + 1
        summary_bits = [
            str(c) + " " + s for s, c in sorted(buckets.items(),
                                                  key=lambda x: -x[1])]
        return CapResult(True,
                         output={"results": results,
                                 "count": len(results),
                                 "by_source": buckets,
                                 "query": q},
                         summary=("🔎 " + str(len(results))
                                  + " Hits für '" + q + "' ("
                                  + ", ".join(summary_bits) + ")"))

class MemoryAddFactTool(_MemoryBackedTool):
    """Fact in Memory speichern. 2026-05-31: vorher in NOVAs prefer-list
    fuer LLMs gelistet (Z. 46739), aber als Tool nicht registriert.
    LLM-Output 'TOOL: memory.add_fact' fuehrte zu 'unknown tool'."""
    name = "memory.add_fact"
    description = "Wissens-Fact speichern (key + value, priority HIGH/MEDIUM/LOW)."
    risk = CAP_RISK_LOW
    args_schema = {"key": "kurzer Schluessel",
                   "value": "Inhalt",
                   "priority": "HIGH (default) | MEDIUM | LOW",
                   "valid_from": "optional ISO timestamp when fact becomes valid",
                   "valid_until": "optional ISO timestamp when fact expires"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        key = str(args.get("key", "")).strip()
        value = str(args.get("value", "")).strip()
        priority = str(args.get("priority", "HIGH") or "HIGH").upper()
        if not key or not value:
            return CapResult(False, error="key und value nötig")
        if priority not in ("HIGH", "MEDIUM", "LOW"):
            priority = "HIGH"
        vf = args.get("valid_from")
        vu = args.get("valid_until")
        self.memory.set_fact(key, value, priority=priority, valid_from=vf, valid_until=vu)
        return CapResult(True,
                         output={"key": key, "priority": priority,
                                 "value_preview": value[:80]},
                         summary="✓ Fact '" + key + "' (" + priority
                                  + ") gespeichert")

class MemoryFactsListTool(_MemoryBackedTool):
    """Alle Facts listen. 2026-05-31 ergänzt."""
    name = "memory.facts_list"
    description = "Alle gespeicherten Facts auflisten (key+value+priority)."
    risk = CAP_RISK_LOW
    args_schema = {"priority": "optional: HIGH|MEDIUM|LOW filter",
                   "limit": "default 50",
                   "include_expired": "false (default) to only active temporal facts"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        prio_filter = (args.get("priority") or "").strip().upper()
        try:
            limit = max(1, min(500, int(args.get("limit", 50))))
        except Exception:
            limit = 50
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                now = _now()
                base = "SELECT key, value, priority, updated_at, valid_from, valid_until, invalidated_by FROM facts"
                if prio_filter in ("HIGH", "MEDIUM", "LOW"):
                    q = base + " WHERE priority=? AND (valid_from IS NULL OR valid_from <= ?) AND (valid_until IS NULL OR valid_until > ?) AND invalidated_by IS NULL ORDER BY updated_at DESC LIMIT ?"
                    rows = conn.execute(q, (prio_filter, now, now, limit)).fetchall()
                else:
                    q = base + " WHERE (valid_from IS NULL OR valid_from <= ?) AND (valid_until IS NULL OR valid_until > ?) AND invalidated_by IS NULL ORDER BY priority, updated_at DESC LIMIT ?"
                    rows = conn.execute(q, (now, now, limit)).fetchall()
            finally:
                conn.close()
        facts = [dict(r) for r in rows]
        return CapResult(True, output={"facts": facts, "count": len(facts)},
                         summary=str(len(facts)) + " Facts (active)"
                                  + (" (" + prio_filter + ")" if prio_filter
                                     else ""))

class MemoryHealthTool(_MemoryBackedTool):
    """SQLite Integrity-Check + Anomalie-Erkennung. Schutz vor Datenverlust."""
    name = "memory.health"
    description = "Prüft DB-Integrität, Größe, letzte Backups, Schema-Version."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        info: Dict[str, Any] = {}
        try:
            db_path = self.memory.db_path
            info["db_path"] = str(db_path)
            info["db_size_bytes"] = db_path.stat().st_size if db_path.exists() else 0
            info["db_size_mb"] = round(info["db_size_bytes"] / (1024*1024), 2)
            # PRAGMA integrity_check
            with self.memory._lock:
                conn = self.memory._connect()
                try:
                    rows = conn.execute("PRAGMA integrity_check").fetchall()
                    info["integrity"] = [r[0] for r in rows]
                    info["integrity_ok"] = info["integrity"] == ["ok"]
                    # Page count
                    pc = conn.execute("PRAGMA page_count").fetchone()
                    ps = conn.execute("PRAGMA page_size").fetchone()
                    info["pages"] = pc[0] if pc else 0
                    info["page_size"] = ps[0] if ps else 0
                    info["journal_mode"] = conn.execute("PRAGMA journal_mode").fetchone()[0]
                    # Counts
                    info["turns"] = conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
                    info["facts"] = conn.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
                    info["observations"] = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
                    info["documents"] = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
                    info["pending_approvals"] = conn.execute(
                        "SELECT COUNT(*) FROM pending_approvals WHERE status='pending'"
                    ).fetchone()[0]
                    info["audit_entries"] = conn.execute("SELECT COUNT(*) FROM tool_audit").fetchone()[0]
                    info["reminders_pending"] = conn.execute(
                        "SELECT COUNT(*) FROM reminders WHERE status='pending'"
                    ).fetchone()[0]
                finally:
                    conn.close()
            # Letztes Backup
            # 2026-05-31 Block ZZ-BackupAge: vorher `or 9e9` machte age=0
            # (frisches backup) zu age=2.5M-Stunden weil `0 or 9e9` → 9e9.
            last_b = self.memory.last_backup_at()
            info["last_backup_at"] = last_b
            if last_b:
                age_s = _iso_to_age_seconds(last_b)
                age_h = (age_s / 3600.0) if age_s is not None else None
            else:
                age_h = None
            info["last_backup_age_hours"] = (round(age_h, 1)
                                              if age_h is not None else None)
            info["backup_overdue"] = (age_h is None or age_h > 24)
            # Panic-Status
            info["panic_active"] = bool(self.memory.get_panic().get("active"))
            return CapResult(True, output=info,
                             summary=("✓ DB OK · " if info.get("integrity_ok") else "⚠ DB CHECK · ") +
                                     str(info["turns"]) + " turns, " +
                                     str(info["facts"]) + " facts, " +
                                     str(info["db_size_mb"]) + " MB")
        except Exception as exc:
            return CapResult(False, error=str(exc))


# ════════════════════════════════════════════════════════════════════════════
# ── KIOS System — portables KI-Gedächtnis das jede KI lesen kann ───────────
# Christian's Wunsch (2026-05-12):
#   "Jede Konversation soll ich speichern können. KI kann selbst Daten
#    speichern/abrufen. Beim nächsten Gespräch ist die KI 'der Alte'."
# ════════════════════════════════════════════════════════════════════════════

class MemoryExportTool(_MemoryBackedTool):
    """Memory als Markdown exportieren — Christian kann mitnehmen."""
    name = "memory.export"
    description = "Memory als Markdown-Datei exportieren."
    risk = CAP_RISK_MEDIUM
    args_schema = {"path": "Ziel-Pfad (default: data/nova_export_TIMESTAMP.md)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        target = args.get("path") or ("data/nova_export_" +
                                       datetime.now().strftime("%Y%m%d_%H%M%S") + ".md")
        p = _cap_resolve_path(target)
        try:
            self.memory.export_markdown(p)
            size = p.stat().st_size if p.exists() else 0
            return CapResult(True, output={"path": str(p), "size_bytes": size},
                             summary="Export → " + str(p) + " (" + str(round(size/1024, 1)) + " KB)")
        except Exception as exc:
            return CapResult(False, error=str(exc))

class MemoryDigestTool(_MemoryBackedTool):
    """Liefert komprimierten 'was weiß NOVA über mich'-Digest. Vermeidet Halluzinationen."""
    name = "memory.digest"
    description = "Liefert komprimierten Digest aus Memory (Facts + jüngste Themen + Identity)."
    risk = CAP_RISK_LOW
    args_schema = {"window": "default 50 letzte Turns"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            w = int(args.get("window", 50))
        except (TypeError, ValueError):
            w = 50
        ident = self.memory.get_identity()
        facts = self.memory.get_facts(priority="HIGH")
        recent = self.memory.recent_turns(w)
        # Themes
        sw = _stopwords_de_en()
        wc: Dict[str, int] = {}
        for t in recent:
            if t.role != "user":
                continue
            for word in re.findall(r"[A-Za-zÄÖÜäöüß]{5,}", t.content.lower()):
                if word not in sw:
                    wc[word] = wc.get(word, 0) + 1
        top = sorted(wc.items(), key=lambda x: -x[1])[:12]
        digest = {
            "identity": {"name": ident.get("name"), "purpose": ident.get("purpose")},
            "high_priority_facts": [{"key": f["key"], "value": f["value"]} for f in facts[:25]],
            "recent_themes": [w for w, _ in top],
            "recent_user_turn_count": sum(1 for t in recent if t.role == "user"),
            "memory_size_mb": round(self.memory.db_path.stat().st_size / (1024*1024), 2),
        }
        return CapResult(True, output=digest,
                         summary="Digest: " + str(len(facts)) + " Facts · " +
                                 str(digest["recent_user_turn_count"]) + " User-Turns · " +
                                 "Top: " + ", ".join([w for w, _ in top[:5]]))


# ── Ollama-Embeddings (echte Semantik, pure stdlib HTTP) ──────────────────
# Konzept-Quelle: Letta/OMEGA vector-search, aber stdlib-only.
# Ollama liefert lokale Embeddings (nomic-embed-text default, 768-dim).
# Wenn Ollama nicht laeuft -> graceful None-Return, BM25 als Fallback.
# Hashing per sha1 zur Deduplizierung: gleicher Text = gleiche Embedding.

__all__ = ['MemorySearchTool', 'MemoryHybridSearchTool', 'MemoryAddFactTool', 'MemoryFactsListTool', 'MemoryHealthTool', 'MemoryExportTool', 'MemoryDigestTool']
