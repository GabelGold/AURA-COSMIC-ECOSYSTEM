"""
nova_pkg.core.f_sync — sync living NOVA → F:\\NOVA_SYSTEM.

Syncs:
- system profile (hardware/software/network snapshot)
- install materials (scripts, tools, key installers if small)
- kernel (nova_pkg + nova.py + tests)
- logs (recent logs mirrored)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

DEFAULT_SRC = Path(r"C:\Users\cschm\NOVA")
DEFAULT_DST = Path(r"F:\NOVA_SYSTEM")


def platform_name() -> str:
    try:
        import platform as _pf

        return _pf.platform()
    except Exception:
        return os.name


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(p: Path, limit: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    try:
        with p.open("rb") as f:
            left = limit
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                h.update(chunk)
                left -= len(chunk)
        return h.hexdigest()[:16]
    except Exception:
        return ""


@dataclass
class SyncReport:
    ok: bool = True
    copied: int = 0
    skipped: int = 0
    errors: List[str] = field(default_factory=list)
    sections: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok and not self.errors,
            "copied": self.copied,
            "skipped": self.skipped,
            "errors": self.errors[:40],
            "sections": self.sections,
            "ts": _now(),
        }


class FSync:
    """Incremental sync C:\\Users\\cschm\\NOVA → F:\\NOVA_SYSTEM."""

    def __init__(
        self,
        src: Optional[Path] = None,
        dst: Optional[Path] = None,
    ) -> None:
        self.src = Path(src or DEFAULT_SRC)
        self.dst = Path(dst or DEFAULT_DST)
        self.kernel_dst = self.dst / "Nova_Kernel"
        self.logs_dst = self.dst / "Logs"
        self.profile_dst = self.dst / "SystemProfile"
        self.materials_dst = self.dst / "InstallMaterials"

    def available(self) -> bool:
        try:
            return self.dst.drive and Path(self.dst.drive + "/").exists()
        except Exception:
            return self.dst.parent.exists() if self.dst.parent else False

    def _copy_file(self, src: Path, dst: Path, report: SyncReport) -> None:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.is_file():
                try:
                    if src.stat().st_mtime <= dst.stat().st_mtime and src.stat().st_size == dst.stat().st_size:
                        report.skipped += 1
                        return
                except Exception:
                    pass
            shutil.copy2(str(src), str(dst))
            report.copied += 1
        except Exception as exc:
            report.errors.append(f"{src.name}: {exc}")
            report.ok = False

    def _copy_tree(
        self,
        src: Path,
        dst: Path,
        report: SyncReport,
        *,
        ignore_names: Sequence[str] = ("__pycache__", ".git", ".venv", "node_modules"),
        max_file_mb: float = 80.0,
    ) -> None:
        if not src.is_dir():
            report.errors.append(f"missing src dir {src}")
            report.ok = False
            return
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = [d for d in dirnames if d not in ignore_names]
            rel = Path(dirpath).relative_to(src)
            for fn in filenames:
                if fn.endswith((".pyc", ".pyo")):
                    continue
                sp = Path(dirpath) / fn
                try:
                    if sp.stat().st_size > max_file_mb * 1024 * 1024:
                        report.skipped += 1
                        continue
                except Exception:
                    continue
                self._copy_file(sp, dst / rel / fn, report)

    def sync_system_profile(self) -> Dict[str, Any]:
        report = SyncReport()
        self.profile_dst.mkdir(parents=True, exist_ok=True)
        profile: Dict[str, Any] = {"ts": _now(), "host": os.environ.get("COMPUTERNAME")}
        try:
            from nova_pkg.core.system_profile import SystemProfile

            sp = SystemProfile()
            if hasattr(sp, "scan") and callable(sp.scan):
                profile["system"] = sp.scan()
            elif hasattr(sp, "refresh") and callable(sp.refresh):
                profile["system"] = sp.refresh()
            else:
                profile["system"] = sp.to_dict() if sp.data else {
                    "platform": platform_name(),
                    "machine": os.environ.get("PROCESSOR_ARCHITECTURE"),
                }
        except Exception as exc:
            profile["system"] = {
                "platform": os.name,
                "machine": os.environ.get("PROCESSOR_ARCHITECTURE"),
                "note": str(exc)[:120],
            }

        # network light
        try:
            import socket

            profile["network"] = {
                "hostname": socket.gethostname(),
                "fqdn": socket.getfqdn(),
            }
        except Exception:
            pass

        out = self.profile_dst / "profile.json"
        out.write_text(json.dumps(profile, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        report.copied += 1
        report.sections["profile_path"] = str(out)
        return report.to_dict()

    def sync_kernel(self) -> Dict[str, Any]:
        report = SyncReport()
        self.kernel_dst.mkdir(parents=True, exist_ok=True)
        # core package
        self._copy_tree(self.src / "nova_pkg", self.kernel_dst / "nova_pkg", report)
        for name in ("nova.py", "requirements.txt", "README.md"):
            p = self.src / name
            if p.is_file():
                self._copy_file(p, self.kernel_dst / name, report)
        # tests (small)
        if (self.src / "tests").is_dir():
            self._copy_tree(self.src / "tests", self.kernel_dst / "tests", report, max_file_mb=5)
        # single_instance + soul critical already in nova_pkg
        manifest = {
            "ts": _now(),
            "copied": report.copied,
            "skipped": report.skipped,
            "src": str(self.src),
            "dst": str(self.kernel_dst),
        }
        (self.kernel_dst / "SYNC_MANIFEST.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        report.sections["kernel"] = str(self.kernel_dst)
        return report.to_dict()

    def sync_materials(self) -> Dict[str, Any]:
        report = SyncReport()
        self.materials_dst.mkdir(parents=True, exist_ok=True)
        tools = self.src / "tools"
        if tools.is_dir():
            # only scripts / small tools
            for p in tools.iterdir():
                if p.is_file() and p.suffix.lower() in (
                    ".ps1",
                    ".py",
                    ".cmd",
                    ".bat",
                    ".vbs",
                    ".md",
                    ".json",
                ):
                    if p.stat().st_size < 2 * 1024 * 1024:
                        self._copy_file(p, self.materials_dst / "tools" / p.name, report)
        # desktop restore + ensure scripts priority
        report.sections["materials"] = str(self.materials_dst)
        return report.to_dict()

    def sync_logs(self, *, max_files: int = 40) -> Dict[str, Any]:
        report = SyncReport()
        self.logs_dst.mkdir(parents=True, exist_ok=True)
        candidates: List[Path] = []
        for folder in (self.src / "data" / "logs", self.src / "logs", self.src / "data"):
            if not folder.is_dir():
                continue
            for p in folder.rglob("*.log"):
                try:
                    if p.stat().st_size < 5 * 1024 * 1024:
                        candidates.append(p)
                except Exception:
                    pass
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for p in candidates[:max_files]:
            rel = p.name
            self._copy_file(p, self.logs_dst / rel, report)
        report.sections["logs"] = str(self.logs_dst)
        report.sections["log_files"] = min(max_files, len(candidates))
        return report.to_dict()

    def sync_all(self) -> Dict[str, Any]:
        if not self.available():
            return {
                "ok": False,
                "error": f"destination not available: {self.dst}",
                "ts": _now(),
            }
        t0 = time.time()
        out = {
            "ok": True,
            "src": str(self.src),
            "dst": str(self.dst),
            "profile": self.sync_system_profile(),
            "kernel": self.sync_kernel(),
            "materials": self.sync_materials(),
            "logs": self.sync_logs(),
            "elapsed_sec": round(time.time() - t0, 2),
            "ts": _now(),
        }
        out["ok"] = all(
            out[k].get("ok", True)
            for k in ("profile", "kernel", "materials", "logs")
            if isinstance(out.get(k), dict)
        )
        # write top-level sync stamp
        try:
            self.dst.mkdir(parents=True, exist_ok=True)
            (self.dst / "LAST_F_SYNC.json").write_text(
                json.dumps(out, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
        except Exception as exc:
            out["stamp_error"] = str(exc)
        return out


def run_f_sync(src: Optional[str] = None, dst: Optional[str] = None) -> Dict[str, Any]:
    return FSync(
        Path(src) if src else None,
        Path(dst) if dst else None,
    ).sync_all()


__all__ = ["FSync", "SyncReport", "run_f_sync", "DEFAULT_SRC", "DEFAULT_DST"]
