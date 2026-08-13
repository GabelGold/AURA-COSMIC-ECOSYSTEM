"""
nova_pkg.features.backup — extracted capability tools (backup.*).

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


class BackupRunTool(_MemoryBackedTool):
    name = "backup.run"
    description = "Memory-Datei sofort sichern (Snapshot per SQLite-Backup-API)."
    risk = CAP_RISK_LOW
    args_schema = {"dest_dir": "optional, default data/backups oder Config 'backup_dir'"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        dest = args.get("dest_dir") or None
        res = run_backup(self.memory, dest_dir=dest)
        return CapResult(res.get("success", False),
                         output=res,
                         summary=("Backup → " + res.get("dest", "?")) if res.get("success")
                                 else ("FAIL: " + (res.get("error") or "?")),
                         error=res.get("error"))

class BackupListTool(_MemoryBackedTool):
    name = "backup.list"
    description = "Letzte Backups listen."
    risk = CAP_RISK_LOW
    args_schema = {"limit": "default 30"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            n = int(args.get("limit", 30))
        except (TypeError, ValueError):
            n = 30
        rows = self.memory.list_backups(n)
        return CapResult(True, output=rows, summary=str(len(rows)) + " Backups")

class BackupVerifyTool(_MemoryBackedTool):
    """Block ZZ-Selfheal-1 (28.05.2026): Backup-Datei verifizieren.

    Pruefen ob ein Backup tatsaechlich ein gueltiges SQLite-File ist + ob
    es PRAGMA integrity_check besteht + ob die Haupt-Tables vorhanden sind.

    Sicherheit fuer Christian: ein nicht-restaurierbares Backup ist
    schlimmer als gar keins. Periodisch verifizieren = echte Self-Heal-
    Eigenschaft die ein Kunde demonstrieren kann.

    Risk: LOW (read-only, oeffnet das Backup ueber separate Connection).
    """
    name = "backup.verify"
    description = ("Prueft ein konkretes Backup auf Integritaet "
                   "(SQLite-Format + integrity_check + Tabellen).")
    risk = CAP_RISK_LOW
    args_schema = {
        "path": ("Pfad zum .bak/.sqlite-Backup. Wenn leer: nimmt das "
                 "juengste Backup aus backup_dir."),
        "quick": ("true (default) = PRAGMA quick_check (schnell, "
                  "Struktur-Check); false = PRAGMA integrity_check "
                  "(langsam, Page-fuer-Page)"),
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path_arg = (args.get("path") or "").strip()
        target_path = None
        if path_arg:
            try:
                target_path = Path(path_arg).expanduser().resolve()
            except Exception as exc:
                return CapResult(False, error=f"Pfad ungueltig: {exc}")
        else:
            # Juengstes Backup aus backup_dir
            backup_dir = _nova_backup_dir(self.memory)
            if not backup_dir.exists():
                return CapResult(False, error=(
                    f"backup_dir existiert nicht: {backup_dir}"))
            candidates = []
            for p in backup_dir.iterdir():
                if p.is_file() and (p.suffix in (".bak", ".sqlite", ".db")
                                     or ".bak" in p.name):
                    try:
                        candidates.append((p.stat().st_mtime, p))
                    except Exception:
                        continue
            if not candidates:
                return CapResult(False, error=(
                    f"keine Backups gefunden in {backup_dir}"))
            candidates.sort(reverse=True)
            target_path = candidates[0][1]
        if not target_path.exists():
            return CapResult(False, error=f"Backup-Datei fehlt: {target_path}")
        size_bytes = target_path.stat().st_size
        if size_bytes < 100:
            return CapResult(False, output={
                "path": str(target_path), "size_bytes": size_bytes,
                "valid": False, "reason": "Datei zu klein (<100 Bytes)",
            }, summary="Backup ungueltig: zu klein")
        # SQLite-Magic-Bytes (16 Byte Header)
        try:
            with open(target_path, "rb") as f:
                magic = f.read(16)
        except Exception as exc:
            return CapResult(False, error=f"Lese-Fehler: {exc}")
        if not magic.startswith(b"SQLite format 3\x00"):
            return CapResult(False, output={
                "path": str(target_path), "size_bytes": size_bytes,
                "valid": False, "reason": "kein SQLite-Format (Magic falsch)",
            }, summary="Backup ungueltig: kein SQLite")
        # Echte SQLite-Pruefung — separate Connection, read-only, kein Lock
        # quick (default true): PRAGMA quick_check — Struktur-Pruefung, schnell
        # quick=false: PRAGMA integrity_check — Page-fuer-Page, langsam
        quick_mode = args.get("quick", True)
        if isinstance(quick_mode, str):
            quick_mode = quick_mode.lower() not in ("false", "0", "no", "")
        try:
            conn = sqlite3.connect(
                "file:" + str(target_path) + "?mode=ro",
                uri=True, timeout=5.0)
            try:
                # PRAGMA quick_check ist 10-100x schneller als integrity_check
                # bei grossen DBs. Findet die meisten Korruptionen.
                pragma = "PRAGMA quick_check" if quick_mode else "PRAGMA integrity_check"
                row = conn.execute(pragma).fetchone()
                integrity_ok = (row and row[0] == "ok")
                integrity_detail = row[0] if row else "?"
                # Wichtige Tables zaehlen
                rows = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
                table_names = sorted(r[0] for r in rows)
                # 2026-05-31 Runde 42: 'audit_log' war Tippfehler — Tabelle
                # heisst 'tool_audit'. Folge: backup.verify markierte JEDES
                # Backup als ungueltig (missing_tables=['audit_log']),
                # auch wenn perfekt. nova_config bleibt richtig.
                expected = {"turns", "facts", "reflections",
                            "pending_approvals", "observations",
                            "tool_audit", "nova_config"}
                missing_tables = expected - set(table_names)
                # Sample-Counts
                counts = {}
                for tbl in ("turns", "facts", "reflections",
                             "observations"):
                    if tbl in table_names:
                        try:
                            r = conn.execute(
                                "SELECT COUNT(*) FROM " + tbl).fetchone()
                            counts[tbl] = int(r[0]) if r else 0
                        except Exception:
                            counts[tbl] = None
            finally:
                conn.close()
        except Exception as exc:
            return CapResult(False, output={
                "path": str(target_path), "size_bytes": size_bytes,
                "valid": False,
                "reason": "SQLite-Open-Fehler: " + str(exc)[:120],
            }, summary="Backup ungueltig: nicht oeffenbar")
        valid = bool(integrity_ok and not missing_tables)
        # Beobachtung als Audit-Spur (selbstheilend-Sichtbarkeit)
        try:
            self.memory.add_observation(
                "backup_verified" if valid else "backup_invalid",
                f"{target_path.name} → {'OK' if valid else 'PROBLEM'}",
                {"path": str(target_path),
                 "valid": valid,
                 "missing_tables": list(missing_tables),
                 "integrity": integrity_detail})
        except Exception:
            pass
        return CapResult(valid, output={
            "path": str(target_path),
            "size_bytes": size_bytes,
            "size_mb": round(size_bytes / (1024*1024), 2),
            "valid": valid,
            "integrity_check": integrity_detail,
            "table_count": len(table_names),
            "tables_present": table_names[:20],
            "tables_missing": list(missing_tables),
            "sample_counts": counts,
        }, summary=(
            f"{target_path.name}: "
            + ("✓ OK" if valid else "✗ PROBLEM")
            + f" ({round(size_bytes/(1024*1024), 2)} MB, "
            + (str(counts.get('turns', 0)) + " Turns)"
               if 'turns' in counts and counts['turns'] is not None
               else f"{len(table_names)} Tabellen)")
        ))

class BackupVerifyAllTool(_MemoryBackedTool):
    """Block ZZ-Selfheal-1: Alle Backups im backup_dir verifizieren.

    Liefert pro Backup ok/fail. Praktisch fuer Mittelstand-Demo:
    'NOVA prueft jede Nacht ihre Backups, hier sind die letzten 10
    Verifikationen, alle gruen.'

    Risk: LOW.
    """
    name = "backup.verify_all"
    description = "Verifiziert alle Backups im backup_dir, liefert Liste mit Status."
    risk = CAP_RISK_LOW
    args_schema = {
        "limit": "max wieviele Backups (default 10 — bei grossen DBs >100 MB)",
        "quick": "true (default) = schnelle Struktur-Pruefung; false = volle integrity_check",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            n_limit = max(1, min(200, int(args.get("limit", 5))))
        except (TypeError, ValueError):
            n_limit = 10
        quick_mode = args.get("quick", True)
        if isinstance(quick_mode, str):
            quick_mode = quick_mode.lower() not in ("false", "0", "no", "")
        backup_dir = _nova_backup_dir(self.memory)
        if not backup_dir.exists():
            return CapResult(False, error=(
                f"backup_dir existiert nicht: {backup_dir}"))
        candidates = []
        for p in backup_dir.iterdir():
            if p.is_file() and (p.suffix in (".bak", ".sqlite", ".db")
                                 or ".bak" in p.name):
                try:
                    candidates.append((p.stat().st_mtime, p))
                except Exception:
                    continue
        candidates.sort(reverse=True)
        candidates = candidates[:n_limit]
        if not candidates:
            return CapResult(True, output={
                "backup_dir": str(backup_dir),
                "checked": 0, "valid": 0, "invalid": 0,
                "results": [],
            }, summary="Keine Backups im backup_dir gefunden")
        # Verifiziere jeden — BackupVerifyTool-Logik wiederverwenden
        verifier = BackupVerifyTool(self.memory)
        results = []
        valid_count = 0
        invalid_count = 0
        for _mtime, path in candidates:
            r = verifier.execute({"path": str(path), "quick": quick_mode})
            out = r.output or {}
            ok = bool(out.get("valid"))
            if ok:
                valid_count += 1
            else:
                invalid_count += 1
            results.append({
                "path": str(path),
                "name": path.name,
                "size_mb": out.get("size_mb"),
                "valid": ok,
                "integrity": out.get("integrity_check"),
                "reason": out.get("reason"),
                "mtime": datetime.fromtimestamp(_mtime).isoformat()[:19],
            })
        return CapResult(True, output={
            "backup_dir": str(backup_dir),
            "checked": len(results),
            "valid": valid_count,
            "invalid": invalid_count,
            "results": results,
        }, summary=(
            f"{valid_count}/{len(results)} Backups OK"
            + (f", {invalid_count} fehlerhaft" if invalid_count else "")
        ))

__all__ = ['BackupRunTool', 'BackupListTool', 'BackupVerifyTool', 'BackupVerifyAllTool']
