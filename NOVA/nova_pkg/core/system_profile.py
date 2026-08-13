"""
nova_pkg.core.system_profile — live system profile + F:\\NOVA_SYSTEM integration.

Reads/writes the machine inventory used by NOVA_SYSTEM builds.
Detects drift between last saved profile and current scan.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import string
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_F_ROOT = Path(r"F:\NOVA_SYSTEM")
DEFAULT_HOME_PROFILE = Path(r"C:\Users\cschm\NOVA\data\system_profile.json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ps(cmd: str, timeout: int = 45) -> str:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return (r.stdout or "").strip()
    except Exception as e:
        return ""


def _parse_json(s: str) -> Any:
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return s


@dataclass
class SystemProfile:
    data: Dict[str, Any] = field(default_factory=dict)
    path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.data)

    def summary_line(self) -> str:
        hw = self.data.get("hardware") or {}
        cpu = hw.get("cpu_raw") or {}
        if isinstance(cpu, list) and cpu:
            cpu = cpu[0]
        name = cpu.get("Name") if isinstance(cpu, dict) else hw.get("processor_string")
        ram = hw.get("ram_gb")
        host = hw.get("hostname") or platform.node()
        return f"{host} · {name} · {ram} GB RAM · profile={self.path or 'memory'}"


class SystemProfileService:
    """Scan, load, save, diff system profiles."""

    def __init__(
        self,
        f_root: Optional[Path] = None,
        home_profile: Optional[Path] = None,
    ) -> None:
        self.f_root = Path(f_root) if f_root else DEFAULT_F_ROOT
        self.home_profile = Path(home_profile) if home_profile else DEFAULT_HOME_PROFILE

    def profile_paths(self) -> Dict[str, str]:
        return {
            "f_system": str(self.f_root),
            "f_profile_json": str(self.f_root / "Systembeschreibung" / "system_profile.json"),
            "f_hardware_md": str(self.f_root / "Systembeschreibung" / "hardware.md"),
            "home_profile": str(self.home_profile),
            "f_exists": str(self.f_root.exists()),
        }

    def scan_live(self) -> SystemProfile:
        cpu = _parse_json(
            _ps(
                "Get-CimInstance Win32_Processor | Select-Object -First 1 "
                "Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json -Compress"
            )
        )
        cs = _parse_json(
            _ps(
                "Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,"
                "TotalPhysicalMemory,UserName | ConvertTo-Json -Compress"
            )
        )
        osinfo = _parse_json(
            _ps(
                "Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,"
                "OSArchitecture,CSName | ConvertTo-Json -Compress"
            )
        )
        gpus = _parse_json(
            _ps(
                "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion "
                "| ConvertTo-Json -Compress"
            )
        )
        ram_gb = None
        if isinstance(cs, dict) and cs.get("TotalPhysicalMemory"):
            try:
                ram_gb = round(int(cs["TotalPhysicalMemory"]) / (1024**3), 1)
            except Exception:
                pass
        disks = []
        for letter in string.ascii_uppercase:
            p = Path(f"{letter}:/")
            if not p.exists():
                continue
            try:
                u = shutil.disk_usage(str(p))
                disks.append(
                    {
                        "drive": f"{letter}:",
                        "total_gb": round(u.total / (1024**3), 1),
                        "free_gb": round(u.free / (1024**3), 1),
                        "used_gb": round((u.total - u.free) / (1024**3), 1),
                    }
                )
            except Exception:
                pass
        data = {
            "built_at": _now(),
            "hardware": {
                "collected_at": _now(),
                "hostname": platform.node(),
                "cpu_raw": cpu,
                "computer_system": cs,
                "os": osinfo,
                "gpu": gpus,
                "ram_gb": ram_gb,
                "python": platform.python_version(),
                "platform": platform.platform(),
                "processor_string": platform.processor(),
                "disks": disks,
            },
            "software": {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "nova_home": str(Path(r"C:\Users\cschm\NOVA")),
            },
            "network": {
                "hostname": socket.gethostname(),
                "fqdn": socket.getfqdn(),
                "nova_default_port": 18791,
            },
            "users": {
                "current_user": os.environ.get("USERNAME"),
                "userprofile": os.environ.get("USERPROFILE"),
            },
            "paths": self.profile_paths(),
        }
        return SystemProfile(data=data)

    def load_saved(self) -> Optional[SystemProfile]:
        for p in (
            self.f_root / "Systembeschreibung" / "system_profile.json",
            self.home_profile,
        ):
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    return SystemProfile(data=data, path=str(p))
                except Exception:
                    continue
        return None

    def save(self, profile: SystemProfile) -> List[str]:
        written = []
        payload = json.dumps(profile.data, indent=2, ensure_ascii=False, default=str)
        targets = [
            self.home_profile,
        ]
        if self.f_root.exists():
            targets.append(self.f_root / "Systembeschreibung" / "system_profile.json")
        for t in targets:
            try:
                t.parent.mkdir(parents=True, exist_ok=True)
                t.write_text(payload, encoding="utf-8")
                written.append(str(t))
            except Exception:
                pass
        profile.path = written[0] if written else profile.path
        return written

    def diff(self, old: SystemProfile, new: SystemProfile) -> Dict[str, Any]:
        changes: List[str] = []
        oh = old.data.get("hardware") or {}
        nh = new.data.get("hardware") or {}
        if oh.get("ram_gb") != nh.get("ram_gb"):
            changes.append(f"RAM {oh.get('ram_gb')} → {nh.get('ram_gb')} GB")
        odisks = {d.get("drive"): d for d in (oh.get("disks") or []) if isinstance(d, dict)}
        ndisks = {d.get("drive"): d for d in (nh.get("disks") or []) if isinstance(d, dict)}
        for drv in sorted(set(odisks) | set(ndisks)):
            if drv not in odisks:
                changes.append(f"Disk hinzugefügt: {drv}")
            elif drv not in ndisks:
                changes.append(f"Disk entfernt: {drv}")
            else:
                of, nf = odisks[drv].get("free_gb"), ndisks[drv].get("free_gb")
                if of is not None and nf is not None and abs(float(of) - float(nf)) > 5:
                    changes.append(f"Disk {drv} free {of}→{nf} GB")
        ocpu = oh.get("cpu_raw")
        ncpu = nh.get("cpu_raw")
        if isinstance(ocpu, dict) and isinstance(ncpu, dict):
            if ocpu.get("Name") != ncpu.get("Name"):
                changes.append(f"CPU {ocpu.get('Name')} → {ncpu.get('Name')}")
        return {
            "changed": bool(changes),
            "changes": changes,
            "old_at": old.data.get("built_at"),
            "new_at": new.data.get("built_at"),
        }

    def build_status(self) -> Dict[str, Any]:
        st: Dict[str, Any] = {
            "f_root": str(self.f_root),
            "f_exists": self.f_root.exists(),
            "tree": {},
            "manifest": None,
            "profile": None,
        }
        if not self.f_root.exists():
            return st
        for name in (
            "Installationsmaterialien",
            "Systembeschreibung",
            "Nova_App_Mirror",
            "System_Logs",
            "Optimierung",
        ):
            p = self.f_root / name
            count = 0
            if p.is_dir():
                for _, _, files in os.walk(p):
                    count += len(files)
            st["tree"][name] = {"exists": p.exists(), "files": count}
        man = self.f_root / "MANIFEST.json"
        if man.is_file():
            try:
                st["manifest"] = json.loads(man.read_text(encoding="utf-8"))
            except Exception as e:
                st["manifest_error"] = str(e)
        saved = self.load_saved()
        if saved:
            st["profile"] = {
                "path": saved.path,
                "summary": saved.summary_line(),
                "built_at": saved.data.get("built_at"),
            }
        return st

    def optimize_hints(self) -> List[Dict[str, str]]:
        """Architect wiring decisions — static policy + live free space."""
        hints = [
            {
                "area": "chat_history",
                "action": "merge",
                "detail": "Turns + Soul emotion side-table; no second chat history DB",
            },
            {
                "area": "embed_cache",
                "action": "accelerate",
                "detail": "Use global EmbeddingCache.cached_embed for repeated queries",
            },
            {
                "area": "self_healing",
                "action": "background",
                "detail": "HealingExecutor outside prompt hot path; ApprovalGate first",
            },
            {
                "area": "sonic",
                "action": "sound_first",
                "detail": "PCM features always; STT optional enrichment only",
            },
            {
                "area": "system_scan",
                "action": "on_demand",
                "detail": "profile_scan only on tool/build — not every chat turn",
            },
            {
                "area": "backup",
                "action": "index_not_clone_isos",
                "detail": "F: keeps indexes for multi-GB ISOs; kernel snapshot without venv",
            },
        ]
        # live: C: free space warning
        try:
            u = shutil.disk_usage("C:/")
            free_gb = u.free / (1024**3)
            if free_gb < 40:
                hints.append(
                    {
                        "area": "disk_c",
                        "action": "cleanup",
                        "detail": f"C: only {free_gb:.0f} GB free — prefer F: for builds/artifacts",
                    }
                )
        except Exception:
            pass
        return hints


def get_default_service() -> SystemProfileService:
    return SystemProfileService()


__all__ = [
    "SystemProfile",
    "SystemProfileService",
    "get_default_service",
    "DEFAULT_F_ROOT",
]
