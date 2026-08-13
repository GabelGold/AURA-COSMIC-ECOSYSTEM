#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AURA orchestrator — discovers and reports the blueprint components.

AURA is the ecosystem name. This file was created for the 2026-08-13
blueprint because no standalone aura_core.py existed in the scanned trees.
It does not merge Destiny into Nova.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
PID_FILE = ROOT / "LOGS" / "nova.pid"


def _exists(rel: str) -> bool:
    return (ROOT / rel).exists()


def inventory() -> Dict[str, Any]:
    items = {
        "NOVA": {
            "entry": "NOVA/nova.py",
            "package": "NOVA/nova_pkg",
            "boot_guard": "NOVA/nova_boot_guard.py",
            "start": "NOVA/start_nova.bat",
        },
        "DESTINY": {
            "archive": "DESTINY/destiny_archive",
            "core": "DESTINY/destiny_archive/src/destiny_core.py",
            "legacy": "DESTINY/destiny_archive/desteny_legacy/desteny.py",
        },
        "NLOS": {
            "boot": "NLOS/boot/unbreakable_boot.py",
            "kernel": "NLOS/kernel/nlos_kernel.py",
            "scheduler": "NLOS/kernel/nlos_scheduler.py",
        },
        "AURA": {"core": "AURA/aura_core.py", "config": "AURA/aura_config.json"},
        "ZOE": {"engine": "ZOE/zoe_engine.py", "config": "ZOE/zoe_config.json"},
        "TRIO": {
            "claude": "TRIO/claude_bridge.py",
            "grok": "TRIO/grok_bridge.py",
            "deepseek": "TRIO/deepseek_bridge.py",
        },
        "TOOLS": {
            "live_check": "TOOLS/live_check.py",
            "harmonizer": "TOOLS/resource_harmonizer.py",
            "self_forge": "TOOLS/self_forge.py",
            "memory": "TOOLS/memory_optimizer.py",
            "manager": "TOOLS/tool_manager.py",
        },
    }
    out: Dict[str, Any] = {"root": str(ROOT), "components": {}}
    for name, paths in items.items():
        present = {k: _exists(v) for k, v in paths.items()}
        out["components"][name] = {
            "ok": all(present.values()),
            "paths": {k: {"rel": v, "exists": present[k]} for k, v in paths.items()},
        }
    return out


def status() -> Dict[str, Any]:
    inv = inventory()
    missing: List[str] = []
    for comp, data in inv["components"].items():
        for key, meta in data["paths"].items():
            if not meta["exists"]:
                missing.append(f"{comp}:{key}")
    inv["missing"] = missing
    inv["healthy"] = not missing
    return inv


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            SYNCHRONIZE = 0x00100000
            handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
            if handle:
                ctypes.windll.kernel32.CloseHandle(handle)
                return True
            return False
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _read_pid() -> Optional[int]:
    if not PID_FILE.exists():
        return None
    try:
        return int(PID_FILE.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def start_nova() -> Dict[str, Any]:
    """Start THIS blueprint's Nova only — never C:\\Users\\cschm\\NOVA."""
    existing = _read_pid()
    if existing and _pid_running(existing):
        return {"ok": True, "already_running": True, "pid": existing, "pid_file": str(PID_FILE)}
    entry = ROOT / "NOVA" / "nova.py"
    if not entry.exists():
        return {"ok": False, "error": "NOVA/nova.py missing"}
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    creation = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(
        [sys.executable, str(entry), "--serve"],
        cwd=str(entry.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation,
    )
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    return {"ok": True, "already_running": False, "pid": proc.pid, "entry": str(entry)}


def stop_nova() -> Dict[str, Any]:
    pid = _read_pid()
    if not pid:
        return {"ok": True, "stopped": False, "note": "no pid file"}
    if not _pid_running(pid):
        PID_FILE.unlink(missing_ok=True)
        return {"ok": True, "stopped": False, "note": "stale pid cleared", "pid": pid}
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False, capture_output=True)
        else:
            os.kill(pid, 15)
    except OSError as exc:
        return {"ok": False, "error": str(exc), "pid": pid}
    PID_FILE.unlink(missing_ok=True)
    return {"ok": True, "stopped": True, "pid": pid}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AURA ecosystem orchestrator")
    parser.add_argument(
        "command",
        nargs="?",
        default="status",
        choices=["status", "inventory", "root", "start", "stop"],
    )
    args = parser.parse_args(argv)
    if args.command == "root":
        print(ROOT)
        return 0
    if args.command == "start":
        payload = start_nova()
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if payload.get("ok") else 1
    if args.command == "stop":
        payload = stop_nova()
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if payload.get("ok") else 1
    payload = status() if args.command == "status" else inventory()
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload.get("healthy", True) else 2


if __name__ == "__main__":
    raise SystemExit(main())
