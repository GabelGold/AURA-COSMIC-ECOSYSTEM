"""
nova_pkg.core.single_instance — only ONE NOVA serve process.

Browsers/tabs are many clients of one server (shared memory, same UI data).
A second `python nova.py --serve` must exit cleanly, not run in parallel.

Lock strategy:
1. If /health on port answers with healthy instance → yield (do not start).
2. Else acquire exclusive lock file with PID (Windows msvcrt / POSIX fcntl).
3. Stale lock (dead PID) is broken automatically.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

DEFAULT_PORT = 18791
_INSTANCE_ID: Optional[str] = None
_LOCK_FH = None  # keep open for lock lifetime


def _default_lock_path(port: int = DEFAULT_PORT) -> Path:
    # Prefer NOVA data dir next to home install
    candidates = [
        Path(r"C:\Users\cschm\NOVA\data"),
        Path(r"F:\NOVA_SYSTEM\Nova_App_Mirror\data"),
        Path(os.environ.get("TEMP") or os.environ.get("TMP") or "."),
    ]
    for c in candidates:
        try:
            c.mkdir(parents=True, exist_ok=True)
            return c / f"nova_serve_{int(port)}.lock"
        except Exception:
            continue
    return Path(f"nova_serve_{int(port)}.lock")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = ctypes.windll.kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
            )
            if h:
                ctypes.windll.kernel32.CloseHandle(h)
                return True
            return False
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def probe_health(port: int = DEFAULT_PORT, host: str = "127.0.0.1", timeout: float = 1.5) -> Optional[Dict[str, Any]]:
    url = f"http://{host}:{int(port)}/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("ok") is not False:
            return data
    except Exception:
        return None
    return None


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=0.5):
            return True
    except Exception:
        return False


@dataclass
class InstanceDecision:
    action: str  # start | yield | takeover_stale
    reason: str
    health: Optional[Dict[str, Any]] = None
    lock_path: str = ""
    existing_pid: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "reason": self.reason,
            "health": self.health,
            "lock_path": self.lock_path,
            "existing_pid": self.existing_pid,
        }


def decide(port: int = DEFAULT_PORT, host: str = "127.0.0.1") -> InstanceDecision:
    """Decide whether this process should start serve or yield."""
    lock_path = _default_lock_path(port)
    health = probe_health(port, host)
    if health is not None:
        up = int(health.get("uptime_sec") or 0)
        # Any answer from /health → yield (even early initializing)
        return InstanceDecision(
            action="yield",
            reason=f"healthy instance already on :{port} (uptime={up}s)",
            health=health,
            lock_path=str(lock_path),
            existing_pid=health.get("pid") or health.get("instance_pid"),
        )

    # Port bound but health not ready yet (boot race) → still yield
    if port_in_use(port, host):
        return InstanceDecision(
            action="yield",
            reason=f"port :{port} already bound (peer booting or health not ready)",
            lock_path=str(lock_path),
        )

    # lock file stale?
    if lock_path.is_file():
        try:
            meta = json.loads(lock_path.read_text(encoding="utf-8"))
            pid = int(meta.get("pid") or 0)
            if pid and _pid_alive(pid):
                # process alive but no health — still yield if port open
                if port_in_use(port, host):
                    return InstanceDecision(
                        "yield",
                        f"lock held by live pid={pid} and port open",
                        lock_path=str(lock_path),
                        existing_pid=pid,
                    )
                # port free but pid alive weird — try start after stale note
                return InstanceDecision(
                    "takeover_stale",
                    f"pid {pid} alive but port free — will try lock",
                    lock_path=str(lock_path),
                    existing_pid=pid,
                )
            return InstanceDecision(
                "takeover_stale",
                f"stale lock pid={pid} dead",
                lock_path=str(lock_path),
                existing_pid=pid,
            )
        except Exception:
            return InstanceDecision(
                "takeover_stale", "corrupt lock file", lock_path=str(lock_path)
            )

    return InstanceDecision("start", "no health, no live lock", lock_path=str(lock_path))


def acquire(
    port: int = DEFAULT_PORT,
    host: str = "127.0.0.1",
    *,
    force: bool = False,
) -> Tuple[bool, InstanceDecision]:
    """
    Acquire exclusive serve lock.
    Returns (should_continue_serve, decision).
    """
    global _LOCK_FH, _INSTANCE_ID
    decision = decide(port, host)
    if decision.action == "yield" and not force:
        return False, decision

    lock_path = Path(decision.lock_path or _default_lock_path(port))
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    # break stale file content if needed
    if decision.action == "takeover_stale" and lock_path.is_file():
        try:
            lock_path.unlink()
        except Exception:
            pass

    try:
        fh = open(lock_path, "a+b")
        fh.seek(0)
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                fh.close()
                # re-check health
                h2 = probe_health(port, host)
                return False, InstanceDecision(
                    "yield",
                    "lock busy (another process holds it)",
                    health=h2,
                    lock_path=str(lock_path),
                )
        else:
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                fh.close()
                return False, InstanceDecision(
                    "yield", "lock busy", lock_path=str(lock_path)
                )

        _INSTANCE_ID = f"{os.getpid()}-{int(time.time())}"
        meta = {
            "pid": os.getpid(),
            "port": int(port),
            "host": host,
            "instance_id": _INSTANCE_ID,
            "started_at": time.time(),
            "python": sys.executable,
        }
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps(meta).encode("utf-8"))
        fh.flush()
        _LOCK_FH = fh
        return True, InstanceDecision(
            "start",
            "lock acquired",
            lock_path=str(lock_path),
            existing_pid=os.getpid(),
        )
    except Exception as exc:
        return False, InstanceDecision(
            "yield", f"lock acquire failed: {exc}", lock_path=str(lock_path)
        )


def release() -> None:
    global _LOCK_FH
    fh = _LOCK_FH
    _LOCK_FH = None
    if fh is None:
        return
    try:
        if sys.platform == "win32":
            import msvcrt

            fh.seek(0)
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            except Exception:
                pass
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        fh.close()
    except Exception:
        pass


def instance_meta(port: int = DEFAULT_PORT) -> Dict[str, Any]:
    """Metadata for /health and /api/v1/ui_sync."""
    return {
        "instance_id": _INSTANCE_ID or f"unbound-{os.getpid()}",
        "pid": os.getpid(),
        "port": int(port),
        "single_instance": True,
        "multi_browser": True,
        "note": (
            "Alle Browser teilen diesen einen Server. "
            "Zweite --serve Instanz beendet sich (yield)."
        ),
    }


def find_nova_pids() -> list:
    """Best-effort list of PIDs that look like nova --serve (Windows)."""
    found = []
    if sys.platform != "win32":
        return found
    try:
        import subprocess

        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process | "
                "Where-Object { $_.CommandLine -match 'nova\\.py' -and $_.CommandLine -match '--serve' } | "
                "Select-Object -ExpandProperty ProcessId",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
        for line in (r.stdout or "").splitlines():
            line = line.strip()
            if line.isdigit():
                found.append(int(line))
    except Exception:
        pass
    return found


def cleanup_extra_servers(keep_pid: Optional[int] = None) -> Dict[str, Any]:
    """
    Kill nova --serve processes except keep_pid (default: current or lock holder).
    """
    keep = keep_pid or os.getpid()
    pids = find_nova_pids()
    killed = []
    skipped = []
    for pid in pids:
        if pid == keep:
            skipped.append(pid)
            continue
        try:
            if sys.platform == "win32":
                import subprocess

                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/F"],
                    capture_output=True,
                    timeout=10,
                )
            else:
                os.kill(pid, 15)
            killed.append(pid)
        except Exception:
            pass
    return {"keep_pid": keep, "killed": killed, "skipped": skipped, "found": pids}


__all__ = [
    "DEFAULT_PORT",
    "InstanceDecision",
    "probe_health",
    "port_in_use",
    "decide",
    "acquire",
    "release",
    "instance_meta",
    "find_nova_pids",
    "cleanup_extra_servers",
]
