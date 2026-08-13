"""
nova_pkg.features.versionguard — code history / memory (no auto-rollback).

Extracted native tools: versionguard.scan|history|status.
Implementation body lives below (from monolith BLOCK VERSIONGUARD).
"""
from __future__ import annotations

import difflib
import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import MemoryBackedTool

# Bind names expected by extracted block
_MemoryBackedTool = MemoryBackedTool

# ============================================================================
# BLOCK VERSIONGUARD — Code-Historie / Erinnerung (kein Auto-Rollback)
# ============================================================================
# Scannt Ordner, erkennt Aenderungen per Hash, speichert Diff-Vorschau
# und Versions-Metadaten in NOVAs SQLite. Aendert NIE User-Dateien.
# ============================================================================

_VG_SKIP_DIRS = frozenset({
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    ".idea", ".vscode", "dist", "build", ".tox", ".mypy_cache",
    "edge_profile", "immutable-core", "backups", "Backups",
})
_VG_EXTS = (
    ".py", ".java", ".c", ".cpp", ".h", ".hpp", ".js", ".ts",
    ".jsx", ".tsx", ".go", ".rs", ".rb", ".cs", ".php", ".swift",
    ".kt", ".scala", ".sh", ".ps1", ".sql", ".md", ".json", ".toml",
    ".yaml", ".yml", ".html", ".css", ".vue", ".svelte",
)
_VG_MAX_CONTENT = 1_500_000
_VG_MAX_DIFF_PREVIEW = 4000


def _ensure_versionguard_tables(memory: "NovaMemory") -> None:
    """SQLite-Tabellen fuer VersionGuard — idempotent, fail-safe."""
    try:
        with memory._lock:
            conn = memory._connect()
            try:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS file_versions ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                    "filepath TEXT NOT NULL,"
                    "version_number TEXT NOT NULL,"
                    "timestamp TEXT NOT NULL,"
                    "file_hash TEXT NOT NULL,"
                    "content_snippet TEXT,"
                    "content_text TEXT,"
                    "diff_preview TEXT,"
                    "UNIQUE(filepath, version_number)"
                    ")"
                )
                cols = {r[1] for r in conn.execute("PRAGMA table_info(file_versions)").fetchall()}
                if "content_text" not in cols:
                    try:
                        conn.execute("ALTER TABLE file_versions ADD COLUMN content_text TEXT")
                    except Exception:
                        pass
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_file_versions_path "
                    "ON file_versions(filepath, timestamp DESC)"
                )
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS version_metadata ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                    "version_number TEXT UNIQUE NOT NULL,"
                    "created_at TEXT NOT NULL,"
                    "comment TEXT,"
                    "major INTEGER DEFAULT 0,"
                    "folder TEXT"
                    ")"
                )
                conn.commit()
            finally:
                conn.close()
    except Exception as exc:
        try:
            print("[VersionGuard] Tabellen-Init fehlgeschlagen:", exc)
        except Exception:
            pass


def _vg_next_version(memory: "NovaMemory") -> str:
    try:
        with memory._lock:
            conn = memory._connect()
            try:
                row = conn.execute(
                    "SELECT version_number FROM version_metadata ORDER BY id DESC LIMIT 1"
                ).fetchone()
            finally:
                conn.close()
        if row and row[0]:
            parts = str(row[0]).split(".")
            if len(parts) == 3:
                try:
                    major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])
                    return f"{major}.{minor}.{patch + 1}"
                except ValueError:
                    pass
            return "1.0.1"
        return "1.0.0"
    except Exception:
        return "1.0.0"


def _vg_file_hash(path: Path) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(1024 * 256)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _vg_read_text(path: Path) -> str:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
        if len(raw) > _VG_MAX_CONTENT:
            return raw[:_VG_MAX_CONTENT]
        return raw
    except Exception:
        return ""


def _vg_diff_preview(old: str, new: str, max_lines: int = 40) -> str:
    if old == new:
        return ""
    diff = list(difflib.unified_diff(
        old.splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile="alt",
        tofile="neu",
        n=2,
    ))
    text = "".join(diff[:max_lines])
    if len(diff) > max_lines:
        text += f"\n... ({len(diff) - max_lines} weitere Diff-Zeilen)\n"
    if len(text) > _VG_MAX_DIFF_PREVIEW:
        text = text[:_VG_MAX_DIFF_PREVIEW] + "\n..."
    return text


def _vg_scan_files(folder: Path) -> List[Path]:
    out: List[Path] = []
    for root, dirs, names in os.walk(str(folder)):
        dirs[:] = [d for d in dirs if d not in _VG_SKIP_DIRS and not d.startswith(".")]
        for name in names:
            low = name.lower()
            if any(low.endswith(ext) for ext in _VG_EXTS):
                out.append(Path(root) / name)
    return sorted(out)


class VersionGuardScanTool(_MemoryBackedTool):
    """Scannt Code-Ordner, erkennt Aenderungen, legt Versions-Erinnerung an.
    Aendert NIE Dateien — nur lesen + Memory."""
    name = "versionguard.scan"
    description = (
        "Scannt einen Code-Ordner, erkennt geaenderte Dateien per Hash, "
        "speichert Diff-Vorschau und Versionsnummer. Nie Auto-Rollback."
    )
    risk = CAP_RISK_LOW
    args_schema = {
        "folder": "Absoluter Pfad zum Ordner (z.B. C:\\MeinProjekt)",
        "comment": "Optional: Notiz zur Version",
        "major": "optional true = Major-Bump (x.0.0)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        folder_raw = str(args.get("folder") or "").strip().strip('"').strip("'")
        comment = str(args.get("comment") or "").strip()
        major = str(args.get("major") or "").strip().lower() in ("1", "true", "yes", "on")
        if not folder_raw:
            return CapResult(False, error="folder fehlt — z.B. folder=C:\\Users\\cschm\\NOVA")
        folder = Path(folder_raw)
        if not folder.is_dir():
            return CapResult(False, error="Kein gueltiger Ordner: " + folder_raw)

        _ensure_versionguard_tables(self.memory)
        files = _vg_scan_files(folder)
        if not files:
            return CapResult(False, error="Keine Code-Dateien in " + str(folder))

        changes: List[Dict[str, Any]] = []
        baselines: List[str] = []
        unchanged = 0

        for fp in files:
            fpath = str(fp.resolve())
            cur_hash = _vg_file_hash(fp)
            if not cur_hash:
                continue
            new_text = _vg_read_text(fp)

            with self.memory._lock:
                conn = self.memory._connect()
                try:
                    row = conn.execute(
                        "SELECT file_hash, content_text, content_snippet FROM file_versions "
                        "WHERE filepath=? ORDER BY id DESC LIMIT 1",
                        (fpath,),
                    ).fetchone()
                finally:
                    conn.close()

            if not row:
                baselines.append(fp.name)
                with self.memory._lock:
                    conn = self.memory._connect()
                    try:
                        conn.execute(
                            "INSERT INTO file_versions "
                            "(filepath, version_number, timestamp, file_hash, "
                            "content_snippet, content_text, diff_preview) "
                            "VALUES (?,?,?,?,?,?,?)",
                            (
                                fpath, "0.0.0",
                                datetime.now(timezone.utc).isoformat(),
                                cur_hash,
                                (new_text[:200] if new_text else "Neue Datei"),
                                new_text,
                                "baseline",
                            ),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                continue

            if isinstance(row, sqlite3.Row):
                old_hash = row["file_hash"]
                old_text = row["content_text"] or ""
            else:
                old_hash = row[0]
                old_text = (row[1] if len(row) > 1 and row[1] is not None else None)
                if old_text is None and len(row) > 2:
                    old_text = row[2] or ""
                old_text = old_text or ""

            if old_hash == cur_hash:
                unchanged += 1
                continue

            diff_prev = _vg_diff_preview(old_text, new_text)
            changes.append({
                "file": fp.name,
                "path": fpath,
                "old_hash": old_hash[:12] + "…",
                "new_hash": cur_hash[:12] + "…",
                "diff_lines": len(diff_prev.splitlines()) if diff_prev else 0,
                "diff_preview": diff_prev[:800],
                "content_text": new_text,
                "hash": cur_hash,
            })

        if not changes and not baselines:
            return CapResult(
                True,
                output={"changed": 0, "unchanged": unchanged, "folder": str(folder)},
                summary=(
                    f"VersionGuard: keine Aenderungen in {len(files)} Dateien "
                    f"({unchanged} unveraendert)."
                ),
            )

        if not changes and baselines:
            return CapResult(
                True,
                output={
                    "changed": 0,
                    "baselines": len(baselines),
                    "folder": str(folder),
                    "new_files": baselines[:50],
                },
                summary=(
                    f"VersionGuard Baseline: {len(baselines)} Dateien erstmals erfasst. "
                    f"Naechster Scan erkennt echte Diffs."
                ),
            )

        if major:
            try:
                with self.memory._lock:
                    conn = self.memory._connect()
                    try:
                        row = conn.execute(
                            "SELECT version_number FROM version_metadata ORDER BY id DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        conn.close()
                if row and row[0] and "." in str(row[0]):
                    maj = int(str(row[0]).split(".")[0]) + 1
                    new_version = f"{maj}.0.0"
                else:
                    new_version = "1.0.0"
            except Exception:
                new_version = _vg_next_version(self.memory)
        else:
            new_version = _vg_next_version(self.memory)

        ts = datetime.now(timezone.utc).isoformat()
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                conn.execute(
                    "INSERT INTO version_metadata "
                    "(version_number, created_at, comment, major, folder) "
                    "VALUES (?,?,?,?,?)",
                    (new_version, ts, comment or None, 1 if major else 0, str(folder)),
                )
                for ch in changes:
                    conn.execute(
                        "INSERT OR REPLACE INTO file_versions "
                        "(filepath, version_number, timestamp, file_hash, "
                        "content_snippet, content_text, diff_preview) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (
                            ch["path"], new_version, ts, ch["hash"],
                            (ch["content_text"] or "")[:200],
                            ch["content_text"],
                            ch["diff_preview"],
                        ),
                    )
                conn.commit()
            finally:
                conn.close()

        last_versions: List[Dict[str, Any]] = []
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                rows = conn.execute(
                    "SELECT version_number, created_at, comment FROM version_metadata "
                    "ORDER BY id DESC LIMIT 5"
                ).fetchall()
                for r in rows:
                    last_versions.append({
                        "version": r[0], "timestamp": r[1], "comment": r[2],
                    })
            finally:
                conn.close()

        lines = [
            f"VersionGuard: neue Version {new_version}",
            f"Ordner: {folder}",
            f"Geaendert: {len(changes)} | Baseline-neu: {len(baselines)} | Unveraendert: {unchanged}",
            "",
            "Aenderungen:",
        ]
        for ch in changes[:30]:
            lines.append(f"  • {ch['file']} ({ch['diff_lines']} Diff-Zeilen)")
            if ch.get("diff_preview"):
                for pl in ch["diff_preview"].strip().splitlines()[:6]:
                    lines.append("      " + pl.rstrip())
        if len(changes) > 30:
            lines.append(f"  … und {len(changes) - 30} weitere")
        if comment:
            lines.append("")
            lines.append("Kommentar: " + comment)
        lines.append("")
        lines.append("Letzte Versionen (Erinnerung, kein Auto-Rollback):")
        for v in last_versions:
            c = f" — {v['comment']}" if v.get("comment") else ""
            ts_s = (v.get("timestamp") or "")[:19]
            lines.append(f"  • {v['version']} ({ts_s}){c}")
        lines.append("")
        lines.append("Hinweis: Nur Transparenz. Dateien wurden nicht veraendert.")

        out_changes = [
            {k: v for k, v in ch.items() if k != "content_text"}
            for ch in changes
        ]
        return CapResult(
            True,
            output={
                "version": new_version,
                "folder": str(folder),
                "changed": len(changes),
                "baselines": len(baselines),
                "unchanged": unchanged,
                "changes": out_changes[:50],
                "last_versions": last_versions,
            },
            summary="\n".join(lines),
        )


class VersionGuardHistoryTool(_MemoryBackedTool):
    """Zeigt Versions-Historie fuer Ordner oder Datei (nur lesend)."""
    name = "versionguard.history"
    description = (
        "Zeigt die letzten Versionen fuer Ordner oder Datei. "
        "Nur lesend — Erinnerung, kein Rollback."
    )
    risk = CAP_RISK_LOW
    args_schema = {
        "folder": "Optional: Ordner-Pfad",
        "file": "Optional: Datei-Pfad",
        "limit": "optional max Eintraege (default 15)",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        folder = str(args.get("folder") or "").strip().strip('"').strip("'")
        filepath = str(args.get("file") or "").strip().strip('"').strip("'")
        try:
            limit = max(1, min(50, int(args.get("limit") or 15)))
        except Exception:
            limit = 15
        if not folder and not filepath:
            return CapResult(False, error="folder oder file angeben")

        _ensure_versionguard_tables(self.memory)
        if filepath:
            q = (
                "SELECT filepath, version_number, timestamp, diff_preview, content_snippet "
                "FROM file_versions WHERE filepath=? ORDER BY id DESC LIMIT ?"
            )
            rp = str(Path(filepath).resolve()) if Path(filepath).exists() else filepath
            params: tuple = (rp, limit)
        else:
            q = (
                "SELECT filepath, version_number, timestamp, diff_preview, content_snippet "
                "FROM file_versions WHERE filepath LIKE ? ORDER BY id DESC LIMIT ?"
            )
            pref = str(Path(folder).resolve()) if Path(folder).exists() else folder
            if not pref.endswith(("\\", "/")):
                pref = pref + "\\"
            params = (pref + "%", limit)

        with self.memory._lock:
            conn = self.memory._connect()
            try:
                rows = conn.execute(q, params).fetchall()
            finally:
                conn.close()

        if not rows:
            return CapResult(True, summary="VersionGuard: noch keine Historie fuer diesen Pfad.")

        hist = []
        lines = [f"VersionGuard Historie ({len(rows)} Eintraege):"]
        for r in rows:
            item = {
                "file": r[0],
                "version": r[1],
                "timestamp": r[2],
                "diff_preview": (r[3] or "")[:300],
                "snippet": (r[4] or "")[:120],
            }
            hist.append(item)
            bn = Path(r[0]).name
            lines.append(f"  • v{r[1]} {bn} @ {(r[2] or '')[:19]}")
            if r[3] and r[3] not in ("baseline", ""):
                for pl in str(r[3]).splitlines()[:3]:
                    lines.append("      " + pl.rstrip())

        return CapResult(True, output={"history": hist}, summary="\n".join(lines))


class VersionGuardStatusTool(_MemoryBackedTool):
    """Kurzer Status: wie viele Versionen, letzte Scans."""
    name = "versionguard.status"
    description = "Status der VersionGuard-Historie (Anzahl Versionen, letzte Eintraege)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        _ensure_versionguard_tables(self.memory)
        with self.memory._lock:
            conn = self.memory._connect()
            try:
                n_ver = conn.execute("SELECT COUNT(*) FROM version_metadata").fetchone()[0]
                n_files = conn.execute(
                    "SELECT COUNT(DISTINCT filepath) FROM file_versions"
                ).fetchone()[0]
                last = conn.execute(
                    "SELECT version_number, created_at, comment, folder "
                    "FROM version_metadata ORDER BY id DESC LIMIT 5"
                ).fetchall()
            finally:
                conn.close()
        lines = [
            f"VersionGuard Status: {n_ver} Versionen, {n_files} Dateien getrackt",
            "Letzte:",
        ]
        out_last = []
        for r in last:
            lines.append(f"  • {r[0]} @ {(r[1] or '')[:19]} {(r[2] or '')}")
            out_last.append(
                {"version": r[0], "at": r[1], "comment": r[2], "folder": r[3]}
            )
        if not last:
            lines.append("  (noch leer — versionguard.scan folder=...)")
        return CapResult(
            True,
            output={"versions": n_ver, "files": n_files, "last": out_last},
            summary="\n".join(lines),
        )



