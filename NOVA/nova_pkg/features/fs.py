"""
nova_pkg.features.fs — filesystem capability tools.

Hardened with pathguard (prefix-based protection). No full monolith hydrate.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from nova_pkg.core.types import (
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.pathguard import check_path, resolve_path
from nova_pkg.features.pathutil import cap_truncate

_cap_resolve_path = resolve_path
_cap_truncate = cap_truncate


class FsReadTool(CapabilityTool):
    name = "fs.read"
    description = "Datei lesen (Text, max 200 KB)."
    risk = CAP_RISK_LOW
    args_schema = {"path": "absoluter Pfad", "max_bytes": "optional, default 200000"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path", "") or "").strip()
        if not path:
            return CapResult(False, error="path fehlt")
        try:
            decision = check_path(path, operation="read", must_exist=True, must_be_file=True)
            if not decision.allowed:
                return CapResult(False, error=decision.reason or "Pfad abgelehnt")
            p = decision.path
            max_bytes = int(args.get("max_bytes") or 200_000)
            data = p.read_bytes()[:max_bytes]
            try:
                text = data.decode("utf-8")
                kind = "utf-8"
            except UnicodeDecodeError:
                try:
                    text = data.decode("cp1252")
                    kind = "cp1252"
                except Exception:
                    text = data.hex()
                    kind = "hex"
            return CapResult(
                True,
                output=text,
                summary=f"Read {len(data)} B ({kind}) from {p.name}",
                meta={"path": str(p), "size": len(data), "encoding": kind},
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


class FsWriteTool(CapabilityTool):
    name = "fs.write"
    description = "Datei schreiben (UTF-8). PathGuard schützt System-Pfade."
    risk = CAP_RISK_MEDIUM
    args_schema = {"path": "Pfad", "content": "neuer Inhalt", "append": "optional bool"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path", "") or "").strip()
        content = args.get("content", "")
        if not path:
            return CapResult(False, error="path fehlt")
        try:
            decision = check_path(path, operation="write")
            if not decision.allowed:
                return CapResult(
                    False,
                    error="Sicherheits-Sperre: " + (decision.reason or str(decision.path)),
                    meta=decision.to_dict(),
                )
            p = decision.path
            p.parent.mkdir(parents=True, exist_ok=True)
            mode = "a" if args.get("append") else "w"
            with open(p, mode, encoding="utf-8") as fh:
                fh.write(str(content))
            raw = str(content).encode("utf-8")
            return CapResult(
                True,
                summary=("Append " if args.get("append") else "Write ")
                + str(len(str(content)))
                + " chars → "
                + p.name,
                meta={"path": str(p), "bytes": len(raw), "pathguard": "ok"},
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


class FsListTool(CapabilityTool):
    name = "fs.list"
    description = "Verzeichnis-Inhalt auflisten."
    risk = CAP_RISK_LOW
    args_schema = {"path": "Ordner-Pfad", "pattern": "optional glob, default *"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path", "") or "").strip()
        pattern = args.get("pattern", "*") or "*"
        if not path:
            return CapResult(False, error="path fehlt")
        try:
            decision = check_path(path, operation="read", must_exist=True, must_be_dir=True)
            if not decision.allowed:
                return CapResult(False, error=decision.reason or "Pfad abgelehnt")
            p = decision.path
            items = []
            for it in sorted(p.glob(str(pattern))):
                try:
                    st = it.stat()
                    items.append(
                        {
                            "name": it.name,
                            "type": "dir" if it.is_dir() else "file",
                            "size": st.st_size,
                            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(
                                timespec="seconds"
                            ),
                        }
                    )
                except Exception:
                    items.append({"name": it.name, "type": "unknown"})
            return CapResult(
                True,
                output=items,
                summary=f"{len(items)} items in {p.name}",
                meta={"path": str(p), "count": len(items)},
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


class FsDeleteTool(CapabilityTool):
    name = "fs.delete"
    description = "Datei/Verzeichnis löschen. PathGuard: System-Bäume + NOVA-Core gesperrt."
    risk = CAP_RISK_HIGH
    args_schema = {"path": "zu löschender Pfad"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path", "") or "").strip()
        if not path:
            return CapResult(False, error="path fehlt")
        try:
            decision = check_path(path, operation="delete", must_exist=True)
            if not decision.allowed:
                return CapResult(
                    False,
                    error="Sicherheits-Sperre: " + (decision.reason or str(decision.path)),
                    meta=decision.to_dict(),
                )
            p = decision.path
            if p.is_dir():
                shutil.rmtree(p)
                return CapResult(
                    True,
                    summary="Verzeichnis gelöscht: " + p.name,
                    meta={"path": str(p), "kind": "dir", "pathguard": "ok"},
                )
            p.unlink()
            return CapResult(
                True,
                summary="Datei gelöscht: " + p.name,
                meta={"path": str(p), "kind": "file", "pathguard": "ok"},
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


class FsMoveTool(CapabilityTool):
    name = "fs.move"
    description = "Datei/Verzeichnis verschieben. PathGuard prüft Quelle und Ziel."
    risk = CAP_RISK_HIGH
    args_schema = {"src": "Quelle", "dst": "Ziel"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        src = str(args.get("src", "") or "").strip()
        dst = str(args.get("dst", "") or "").strip()
        if not src or not dst:
            return CapResult(False, error="src und dst nötig")
        try:
            ds = check_path(src, operation="delete", must_exist=True)
            if not ds.allowed:
                return CapResult(False, error="Quelle gesperrt: " + ds.reason, meta=ds.to_dict())
            dd = check_path(dst, operation="write")
            if not dd.allowed:
                return CapResult(False, error="Ziel gesperrt: " + dd.reason, meta=dd.to_dict())
            ps, pd = ds.path, dd.path
            pd.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ps), str(pd))
            return CapResult(
                True,
                summary=ps.name + " → " + str(pd),
                meta={"src": str(ps), "dst": str(pd), "pathguard": "ok"},
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


class FsMkdirTool(CapabilityTool):
    name = "fs.mkdir"
    description = "Verzeichnis erstellen (inkl. Parents). System-Bäume gesperrt."
    risk = CAP_RISK_MEDIUM
    args_schema = {"path": "neues Verzeichnis"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path", "") or "").strip()
        if not path:
            return CapResult(False, error="path fehlt")
        try:
            decision = check_path(path, operation="mkdir")
            if not decision.allowed:
                return CapResult(False, error="Sicherheits-Sperre: " + decision.reason)
            p = decision.path
            p.mkdir(parents=True, exist_ok=True)
            return CapResult(
                True,
                summary="Erstellt: " + str(p),
                meta={"path": str(p), "pathguard": "ok"},
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


__all__ = [
    "FsReadTool",
    "FsWriteTool",
    "FsListTool",
    "FsDeleteTool",
    "FsMoveTool",
    "FsMkdirTool",
]
