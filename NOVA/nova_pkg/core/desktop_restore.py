"""
nova_pkg.core.desktop_restore — NOVA appears after reboot.

- Backup current desktop shortcuts
- Create NOVA.lnk (single-instance start)
- Autostart entry (Startup folder + optional scheduled task)
- Restore after crash/reboot via Ensure + health probe
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_NOVA_ROOT = Path(r"C:\Users\cschm\NOVA")
DEFAULT_PORT = 18791


def _desktop() -> Path:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    # OneDrive Desktop fallback
    for p in (
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        Path(os.environ.get("PUBLIC") or "C:/Users/Public") / "Desktop",
    ):
        if p.is_dir():
            return p
    return home / "Desktop"


def _startup() -> Path:
    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    return appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


@dataclass
class DesktopRestoreReport:
    ok: bool
    actions: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    paths: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "actions": self.actions,
            "errors": self.errors,
            "paths": self.paths,
            "ts": datetime.now(timezone.utc).isoformat(),
        }


class DesktopRestore:
    """Install / backup / restore NOVA desktop presence."""

    def __init__(self, nova_root: Optional[Path] = None, port: int = DEFAULT_PORT) -> None:
        self.root = Path(nova_root or DEFAULT_NOVA_ROOT)
        self.port = int(port)
        self.desktop = _desktop()
        self.startup = _startup()
        self.backup_dir = self.desktop / "_NOVA_DESKTOP_BACKUP"
        self.state_path = self.root / "data" / "desktop_restore_state.json"

    def backup_desktop(self) -> DesktopRestoreReport:
        rep = DesktopRestoreReport(ok=True)
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = self.backup_dir / stamp
            dest.mkdir(parents=True, exist_ok=True)
            n = 0
            for p in self.desktop.iterdir():
                name = p.name.lower()
                if not (name.endswith(".lnk") or name.endswith(".url")):
                    continue
                if "nova" not in name and "nova" not in p.stem.lower():
                    continue
                try:
                    shutil.copy2(str(p), str(dest / p.name))
                    n += 1
                except Exception as exc:
                    rep.errors.append(f"backup {p.name}: {exc}")
            rep.actions.append(f"backed_up_{n}_nova_shortcuts")
            rep.paths["backup"] = str(dest)
            self._save_state({"last_backup": str(dest), "count": n})
        except Exception as exc:
            rep.ok = False
            rep.errors.append(str(exc))
        return rep

    def _shortcut_via_ps(
        self, lnk: Path, target: str, args: str, workdir: str, desc: str, icon: str = ""
    ) -> None:
        # PowerShell COM shortcut — portable, no pywin32
        icon_line = ""
        if icon and Path(icon).is_file():
            icon_line = f'$s.IconLocation = "{icon},0"'
        ps = f"""
$W = New-Object -ComObject WScript.Shell
$s = $W.CreateShortcut('{str(lnk).replace("'", "''")}')
$s.TargetPath = '{target.replace("'", "''")}'
$s.Arguments = '{args.replace("'", "''")}'
$s.WorkingDirectory = '{workdir.replace("'", "''")}'
$s.Description = '{desc.replace("'", "''")}'
{icon_line}
$s.Save()
"""
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
        )

    def create_shortcuts(self) -> DesktopRestoreReport:
        rep = DesktopRestoreReport(ok=True)
        ensure = self.root / "tools" / "Ensure-Nova-SingleInstance.ps1"
        single = self.root / "tools" / "Nova-Single-Start.ps1"
        start_script = ensure if ensure.is_file() else single
        icon = self.root / "data" / "nova.ico"
        if not icon.is_file():
            icon = self.root / "nova.ico"

        if not start_script.is_file():
            rep.ok = False
            rep.errors.append(f"start script missing: {start_script}")
            return rep

        args = (
            f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Normal '
            f'-File "{start_script}"'
        )
        targets = [
            (self.desktop / "NOVA.lnk", "Desktop NOVA single-instance"),
            (self.desktop / "Nova 2026 Start.lnk", "Nova 2026 Start"),
        ]
        for lnk, desc in targets:
            try:
                self._shortcut_via_ps(
                    lnk,
                    "powershell.exe",
                    args,
                    str(self.root),
                    desc,
                    str(icon) if icon.is_file() else "",
                )
                if lnk.is_file():
                    rep.actions.append(f"shortcut:{lnk.name}")
                    rep.paths[lnk.name] = str(lnk)
                else:
                    rep.errors.append(f"shortcut not created: {lnk}")
                    rep.ok = False
            except Exception as exc:
                rep.ok = False
                rep.errors.append(str(exc))

        # Stop shortcut if available
        stop = self.root / "tools" / "Stop-Nova-Alles.cmd"
        if stop.is_file():
            try:
                stop_lnk = self.desktop / "Nova Beenden.lnk"
                self._shortcut_via_ps(
                    stop_lnk, str(stop), "", str(self.root), "Nova beenden",
                    str(icon) if icon.is_file() else "",
                )
                if stop_lnk.is_file():
                    rep.actions.append("shortcut:Nova Beenden.lnk")
            except Exception as exc:
                rep.errors.append(str(exc))
        return rep

    def install_autostart(self) -> DesktopRestoreReport:
        rep = DesktopRestoreReport(ok=True)
        ensure = self.root / "tools" / "Ensure-Nova-SingleInstance.ps1"
        if not ensure.is_file():
            rep.ok = False
            rep.errors.append("Ensure-Nova-SingleInstance.ps1 missing")
            return rep
        try:
            self.startup.mkdir(parents=True, exist_ok=True)
            lnk = self.startup / "NOVA-Autostart.lnk"
            args = (
                f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden '
                f'-File "{ensure}"'
            )
            icon = self.root / "data" / "nova.ico"
            self._shortcut_via_ps(
                lnk,
                "powershell.exe",
                args,
                str(self.root),
                "NOVA single-instance autostart",
                str(icon) if icon.is_file() else "",
            )
            if lnk.is_file():
                rep.actions.append("autostart_startup_folder")
                rep.paths["autostart"] = str(lnk)
            else:
                rep.ok = False
                rep.errors.append("autostart lnk missing after create")
        except Exception as exc:
            rep.ok = False
            rep.errors.append(str(exc))
        return rep

    def restore_after_crash(self) -> DesktopRestoreReport:
        """Ensure exactly one serve is up; recreate shortcuts if missing."""
        rep = DesktopRestoreReport(ok=True)
        # shortcuts
        if not (self.desktop / "NOVA.lnk").is_file():
            sub = self.create_shortcuts()
            rep.actions.extend(sub.actions)
            rep.errors.extend(sub.errors)
            if not sub.ok:
                rep.ok = False
        # server health
        try:
            from nova_pkg.core.single_instance import probe_health

            h = probe_health(self.port, timeout=2.0)
            if h is None:
                ensure = self.root / "tools" / "Ensure-Nova-SingleInstance.ps1"
                if ensure.is_file():
                    subprocess.run(
                        [
                            "powershell",
                            "-NoProfile",
                            "-ExecutionPolicy",
                            "Bypass",
                            "-File",
                            str(ensure),
                        ],
                        capture_output=True,
                        timeout=120,
                        encoding="utf-8",
                        errors="replace",
                    )
                    rep.actions.append("ensure_single_instance_ran")
                h2 = probe_health(self.port, timeout=2.0)
                if h2 is None:
                    rep.ok = False
                    rep.errors.append("server still down after ensure")
                else:
                    rep.actions.append("server_restored")
            else:
                rep.actions.append("server_already_healthy")
                rep.paths["instance_id"] = str(h.get("instance_id") or "")
        except Exception as exc:
            rep.errors.append(str(exc))
        return rep

    def install_all(self) -> Dict[str, Any]:
        """Full desktop restore install: backup → shortcuts → autostart."""
        parts = {
            "backup": self.backup_desktop().to_dict(),
            "shortcuts": self.create_shortcuts().to_dict(),
            "autostart": self.install_autostart().to_dict(),
        }
        ok = all(parts[k].get("ok") for k in parts)
        state = {
            "installed_at": datetime.now(timezone.utc).isoformat(),
            "ok": ok,
            "parts": parts,
            "desktop": str(self.desktop),
            "port": self.port,
        }
        self._save_state(state)
        return state

    def status(self) -> Dict[str, Any]:
        nova_lnk = self.desktop / "NOVA.lnk"
        auto = self.startup / "NOVA-Autostart.lnk"
        return {
            "desktop": str(self.desktop),
            "nova_lnk": nova_lnk.is_file(),
            "autostart_lnk": auto.is_file(),
            "backup_dir": str(self.backup_dir),
            "state": self._load_state(),
            "port": self.port,
        }

    def _save_state(self, data: Dict[str, Any]) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            prev = self._load_state()
            prev.update(data)
            self.state_path.write_text(
                json.dumps(prev, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except Exception:
            pass

    def _load_state(self) -> Dict[str, Any]:
        try:
            if self.state_path.is_file():
                return json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}


def install_desktop_restore(nova_root: Optional[str] = None) -> Dict[str, Any]:
    return DesktopRestore(Path(nova_root) if nova_root else None).install_all()


__all__ = [
    "DesktopRestore",
    "DesktopRestoreReport",
    "install_desktop_restore",
    "DEFAULT_NOVA_ROOT",
]
