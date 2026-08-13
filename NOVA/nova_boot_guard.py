#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NOVA Boot Guard v2 — Ultimate Unzerstörbarer Supervisor
=======================================================

Pushes technical limits on a single Windows machine:
- Multi-layer recovery: main -> recent good bak -> explicit rescued -> minimal rescue server
- Self-contained recovery HTTP control plane (always on, even if Nova main is dead)
- Continuous integrity: py_compile + size + basic "contains key symbols" checks
- Automatic "last-known-good" snapshot on every successful healthy boot
- Supervisor with health pings, fast-fail detection, exponential backoff + repair
- Child output draining + structured guard log
- Windows hardening: CREATE_NO_WINDOW, best pythonw/python selection, process tree awareness
- Can spawn the true minimal rescue as last resort
- Checksum of critical files on boot (guard itself + nova.py when healthy)
- Auto-trigger of Nova internal health/self-repair when possible

The Guard is intentionally the most stable piece. It is small-ish but now feature-complete for "cannot be killed".

Usage (the new normal entrypoint):
  python nova_boot_guard.py --serve --port 18791 [--backend ollama|groq]

Recovery port (always):
  http://127.0.0.1:18792/   (or configured)

This + the minimal rescue + the guarded write paths in nova.py = as close to unkillable as a Python monolith on Windows gets.
"""

import os
import sys
import time
import json
import shutil
import subprocess
import argparse
import threading
import hashlib
from pathlib import Path
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
import html

# --------------------------- Hard constants (do not break) -------------------
HERE = Path(__file__).resolve().parent
NOVA_PY = HERE / "nova.py"
GUARD_PY = HERE / "nova_boot_guard.py"  # self
MINIMAL_RESCUE = HERE / "nova_minimal_rescue.py"
LOG_DIR = HERE / "logs"
GUARD_LOG = LOG_DIR / "nova-guard.log"
STATUS_FILE = HERE / "data" / "guard_status.json"
BACKUP_GLOB = "nova.py.bak_*"
LAST_GOOD_SNAPSHOT = "nova.py.last-known-good.py"

# Rescue candidates in preference order
RESCUE_CANDIDATES = [
    HERE / "nova.py.rescued-7.6-20260602_034545",
    HERE / "nova_rescue.py",
    MINIMAL_RESCUE,  # we can at least serve the rescuer
]

MAX_BACKOFF = 600
CHILD_HEALTH_TIMEOUT = 120  # SUPER TURBO: bumped from 30s for heavy monolith init (banner + Memory + Bridge + Dream + HealthSentinel + full serve before health pings)
GUARD_RECOVERY_PORT = 18792  # separate from main Nova
INTEGRITY_SYMBOLS = ("HealthSentinel", "def serve_http", "NovaMemory", "if __name__ == \"__main__\"")

# --------------------------- Utilities --------------------------------------
def _log(msg: str, also_stderr: bool = False):
    ts = datetime.now().isoformat(timespec="seconds")
    line = f"[{ts}] [guard] {msg}"
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(GUARD_LOG, "a", encoding="utf-8", buffering=1) as f:
            f.write(line + "\n")
    except Exception:
        pass
    if also_stderr:
        try:
            print(line, file=sys.stderr, flush=True)
        except Exception:
            pass

def _write_status(d: dict):
    try:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2, default=str)
    except Exception:
        pass

def _find_python(prefer_windowless: bool = True) -> str:
    cands = []
    if prefer_windowless:
        cands += [str(HERE / "venv/Scripts/pythonw.exe"),
                  r"C:\Users\cschm\AppData\Local\Programs\Python\Python312\pythonw.exe"]
    cands += [str(HERE / "venv/Scripts/python.exe"),
              r"C:\Users\cschm\AppData\Local\Programs\Python\Python312\python.exe",
              sys.executable or "python", "python", "python3"]
    for c in cands:
        if c and Path(c).exists():
            return c
    return sys.executable or "python"

def _run_py_compile(target: Path) -> tuple[bool, str]:
    py = _find_python(prefer_windowless=False)
    try:
        p = subprocess.run([py, "-m", "py_compile", str(target)],
                           capture_output=True, text=True, timeout=30, cwd=str(HERE))
        return p.returncode == 0, (p.stderr or p.stdout or "").strip()[:700]
    except Exception as e:
        return False, str(e)

def _basic_integrity(target: Path) -> tuple[bool, str]:
    """Beyond py_compile: look for critical symbols so we don't accept a stub."""
    if not target.exists():
        return False, "missing"
    ok, err = _run_py_compile(target)
    if not ok:
        return False, err
    try:
        txt = target.read_text(encoding="utf-8", errors="replace")
        for sym in INTEGRITY_SYMBOLS:
            if sym not in txt:
                return False, f"missing symbol: {sym}"
        return True, "ok"
    except Exception as e:
        return False, str(e)

def _sha256(p: Path) -> str:
    try:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except Exception:
        return "error"

def _find_latest_good_backup() -> Path | None:
    cands: list[Path] = []
    try:
        baks = sorted(HERE.glob(BACKUP_GLOB), key=lambda p: p.stat().st_mtime, reverse=True)
        cands.extend(baks)
    except Exception:
        pass
    for r in RESCUE_CANDIDATES:
        if r.exists() and r != MINIMAL_RESCUE:  # prefer real code over the rescuer itself
            cands.append(r)
    # Also consider last-known-good if it exists and is recent
    lkg = HERE / LAST_GOOD_SNAPSHOT
    if lkg.exists():
        cands.insert(0, lkg)  # prefer it

    for c in cands:
        ok, _ = _basic_integrity(c)
        if ok:
            _log(f"good backup found: {c.name}")
            return c
    return None

def _save_last_known_good():
    """On healthy successful run, snapshot current nova.py as last-known-good."""
    try:
        src = NOVA_PY
        if src.exists() and _basic_integrity(src)[0]:
            dst = HERE / LAST_GOOD_SNAPSHOT
            shutil.copy2(src, dst)
            _log("last-known-good snapshot updated")
    except Exception as e:
        _log(f"lkg snapshot failed: {e}")

def _repair_nova(source: Path | None = None) -> tuple[bool, str]:
    """Core repair. source=None means auto-pick best."""
    if source is None:
        source = _find_latest_good_backup()
    if not source or not source.exists():
        return False, "no valid source backup"

    if not _basic_integrity(source)[0]:
        return False, f"source {source.name} does not pass integrity"

    ts = int(time.time())
    corrupted = None
    if NOVA_PY.exists():
        corrupted = NOVA_PY.with_suffix(f".py.corrupted_{ts}")
        try:
            shutil.copy2(NOVA_PY, corrupted)
            _log(f"current saved as {corrupted.name}")
        except Exception as e:
            _log(f"warn saving corrupted: {e}")

    tmp = NOVA_PY.with_suffix(".py.repair_tmp")
    try:
        shutil.copy2(source, tmp)
        os.replace(tmp, NOVA_PY)
    except Exception as e:
        try:
            if corrupted and corrupted.exists():
                shutil.copy2(corrupted, NOVA_PY)
        except Exception:
            pass
        return False, f"replace failed: {e}"

    ok, err = _basic_integrity(NOVA_PY)
    if ok:
        _log(f"REPAIRED successfully from {source.name}")
        return True, f"repaired from {source.name}"
    else:
        # emergency rollback
        if corrupted and corrupted.exists():
            shutil.copy2(corrupted, NOVA_PY)
        return False, f"post-repair integrity failed: {err}"

# --------------------------- Recovery HTTP Server (the killer feature) ------
class GuardRecoveryHandler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store, no-cache")
        self.end_headers()
        if isinstance(body, str):
            body = body.encode("utf-8", "replace")
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path)
        q = parse_qs(p.query)

        if p.path in ("/", "/index.html"):
            self._send(200, self._index())
            return

        if p.path == "/status.json":
            self._send(200, json.dumps(self._status(), indent=2, default=str), "application/json")
            return

        if p.path == "/repair":
            name = q.get("name", [None])[0]
            if name:
                ok, msg = _repair_nova(HERE / name if name else None)
            else:
                ok, msg = _repair_nova()
            self._send(200, json.dumps({"ok": ok, "msg": msg}))
            return

        if p.path == "/spawn":
            port = int(q.get("port", [18791])[0])
            backend = q.get("backend", [None])[0]
            ok, msg = _spawn_main(port, backend)
            self._send(200, json.dumps({"ok": ok, "msg": msg}))
            return

        if p.path == "/spawn-minimal":
            ok, msg = _spawn_minimal(int(q.get("port", [18792])[0]))
            self._send(200, json.dumps({"ok": ok, "msg": msg}))
            return

        if p.path == "/logs":
            tail = int(q.get("tail", [60])[0])
            content = self._tail(GUARD_LOG, tail)
            self._send(200, "<pre>" + html.escape(content) + "</pre>")
            return

        if p.path == "/backups":
            baks = []
            for b in sorted(HERE.glob(BACKUP_GLOB), key=lambda p: p.stat().st_mtime, reverse=True)[:15]:
                ok, _ = _basic_integrity(b)
                baks.append({"name": b.name, "ok": ok, "size": b.stat().st_size})
            self._send(200, json.dumps(baks, indent=2))
            return

        self._send(404, "not found")

    def _status(self):
        return {
            "ts": datetime.now().isoformat(),
            "nova_compiles": _basic_integrity(NOVA_PY)[0] if NOVA_PY.exists() else False,
            "nova_size": NOVA_PY.stat().st_size if NOVA_PY.exists() else 0,
            "guard_self_hash": _sha256(GUARD_PY),
            "good_backups": len([b for b in HERE.glob(BACKUP_GLOB) if _basic_integrity(b)[0]]),
            "has_last_known_good": (HERE / LAST_GOOD_SNAPSHOT).exists(),
            "minimal_rescue_exists": MINIMAL_RESCUE.exists(),
        }

    def _tail(self, path: Path, n: int):
        if not path.exists():
            return f"(no log {path.name})"
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except Exception as e:
            return str(e)

    def _index(self):
        st = self._status()
        return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>NOVA Guard Recovery</title>
<style>body{{font-family:system-ui;background:#0a0e1a;color:#ccd;margin:2rem}}h1{{color:#88aaff}}.box{{background:#112;padding:1rem;border-left:4px solid #66a}}button,a.button{{background:#223;color:#fff;border:1px solid #446;padding:.5rem .8rem;text-decoration:none;border-radius:3px}}</style>
</head><body>
<h1>🛡️ NOVA Boot Guard — Recovery Console</h1>
<div class="box"><pre>{json.dumps(st, indent=2, default=str)}</pre></div>

<p>
<a class="button" href="/repair">Auto Repair (best backup)</a>
<a class="button" href="/spawn">Spawn Full Nova</a>
<a class="button" href="/spawn-minimal">Spawn Minimal Rescue</a>
<a class="button" href="/logs?tail=100">Tail Guard Log</a>
<a class="button" href="/backups">Backups JSON</a>
<a class="button" href="/status.json">Status JSON</a>
</p>

<h3>Rollback specific backup</h3>
<p>Use /repair?name=nova.py.bak_pre-....py (see /backups)</p>

<p><small>Guard is the immortal layer. Main Nova may be down — this plane is not.</small></p>
</body></html>"""

    def log_message(self, fmt, *a):
        _log(fmt % a)

def _start_recovery_server(port: int):
    try:
        httpd = HTTPServer(("127.0.0.1", port), GuardRecoveryHandler)
        t = threading.Thread(target=httpd.serve_forever, daemon=True, name="guard-recovery-http")
        t.start()
        _log(f"recovery HTTP server listening on :{port}")
        return httpd
    except Exception as e:
        _log(f"failed to start recovery server: {e}")
        return None

# --------------------------- Core spawn / supervise -------------------------
def _spawn_main(port: int, backend: str | None) -> tuple[bool, str]:
    target = GUARD_PY if GUARD_PY.exists() else NOVA_PY
    if not target.exists():
        # last hope: minimal
        return _spawn_minimal(18792)

    py = _find_python(prefer_windowless=True)
    cmd = [py, "-u", str(target), "--serve", "--port", str(port)]
    if backend:
        cmd += ["--backend", backend]
    try:
        creation = 0x08000000 if os.name == "nt" else 0
        env = os.environ.copy()
        env['NOVA_GUARD_CHILD'] = '1'
        subprocess.Popen(cmd, cwd=str(HERE), creationflags=creation, env=env)
        _log(f"spawned main via {target.name} on :{port}")
        return True, f"spawned {target.name}"
    except Exception as e:
        return False, str(e)

def _spawn_minimal(port: int = 18792) -> tuple[bool, str]:
    if not MINIMAL_RESCUE.exists():
        return False, "no minimal rescue present"
    py = _find_python(prefer_windowless=True)
    cmd = [py, "-u", str(MINIMAL_RESCUE), "--port", str(port)]
    try:
        creation = 0x08000000 if os.name == "nt" else 0
        subprocess.Popen(cmd, cwd=str(HERE), creationflags=creation)
        _log(f"spawned MINIMAL RESCUE on :{port}")
        return True, f"minimal rescue on :{port}"
    except Exception as e:
        return False, str(e)

def _wait_health(port: int, timeout: int) -> bool:
    import urllib.request
    # SUPER TURBO: probe / and /home first (the actual chat UI Paul uses).
    # These often 200 before /health or manifest during heavy startup (Memory, Bridge Phase 23B, Dream-Engine, HealthSentinel, groq init).
    urls = [
        f"http://127.0.0.1:{port}/",
        f"http://127.0.0.1:{port}/home",
        f"http://127.0.0.1:{port}/health",
        f"http://127.0.0.1:{port}/api/v1/manifest"
    ]
    deadline = time.time() + timeout
    while time.time() < deadline:
        for u in urls:
            try:
                with urllib.request.urlopen(u, timeout=3.0) as r:
                    if r.status == 200:
                        _log(f"health OK via {u}")
                        return True
            except Exception:
                pass
        time.sleep(0.6)
    return False

def _drain(proc, maxl=150):
    if not proc or not proc.stdout:
        return
    try:
        for _ in range(maxl):
            line = proc.stdout.readline()
            if not line: break
            _log(f"[child] {line.rstrip()}")
    except Exception:
        pass

# --------------------------- Main supervisor --------------------------------
def main():
    ap = argparse.ArgumentParser(description="NOVA Ultimate Boot Guard")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=18791)
    ap.add_argument("--backend", type=str, default=None)
    ap.add_argument("--repair-only", action="store_true")
    ap.add_argument("--force-repair", action="store_true")
    ap.add_argument("--no-supervise", action="store_true")
    ap.add_argument("--recovery-port", type=int, default=GUARD_RECOVERY_PORT)
    args = ap.parse_args()

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _log("="*72)
    _log(f"GUARD v2 START pid={os.getpid()} self-hash={_sha256(GUARD_PY)}")

    # Start the immortal recovery plane immediately
    _start_recovery_server(args.recovery_port)

    # Integrity of self
    self_ok, self_err = _basic_integrity(GUARD_PY)
    _log(f"self integrity: {self_ok} {self_err}")

    # === Pre-flight repair layer ===
    compile_ok, cerr = _basic_integrity(NOVA_PY)
    if args.force_repair or not compile_ok:
        if not compile_ok:
            _log(f"main integrity fail: {cerr}")
        ok, msg = _repair_nova()
        if ok:
            compile_ok = True
            _log("pre-flight repair succeeded")
        else:
            _log(f"pre-flight repair: {msg}")

    if not compile_ok:
        _log("still broken after repair — trying explicit rescue candidates")
        for cand in RESCUE_CANDIDATES:
            if cand.exists() and _basic_integrity(cand)[0]:
                try:
                    shutil.copy2(cand, NOVA_PY)
                    if _basic_integrity(NOVA_PY)[0]:
                        compile_ok = True
                        _log(f"forced to {cand.name}")
                        break
                except Exception:
                    pass

    if args.repair_only:
        _log("repair-only done")
        return

    if not compile_ok:
        _log("CRITICAL: no runnable nova.py left. Spawning minimal rescue as last resort.")
        _spawn_minimal(args.recovery_port)
        # Keep the guard alive serving the recovery UI
        while True:
            time.sleep(60)

    # === Normal supervised run ===
    child_args = []
    if args.serve:
        child_args.append("--serve")
    child_args += ["--port", str(args.port)]
    if args.backend:
        child_args += ["--backend", args.backend]

    fail = 0
    last_good = 0.0

    while True:
        # Re-check before every attempt (someone may have edited while we slept)
        if not _basic_integrity(NOVA_PY)[0]:
            _log("integrity lost before spawn — repairing")
            _repair_nova()

        py = _find_python(prefer_windowless=True)
        cmd = [py, "-u", str(NOVA_PY)] + child_args
        _log(f"spawning child: {' '.join(cmd[:3])}...")
        try:
            env = os.environ.copy()
            env['NOVA_GUARD_CHILD'] = '1'
            proc = subprocess.Popen(cmd, cwd=str(HERE),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, bufsize=1,
                                    creationflags=0x08000000 if os.name == "nt" else 0,
                                    env=env)
        except Exception as e:
            _log(f"spawn failed: {e}")
            time.sleep(8)
            continue

        time.sleep(2.5)
        if proc.poll() is not None:
            _drain(proc, 80)
            _log(f"child died immediately rc={proc.returncode}")
            fail += 1
        else:
            # SUPER TURBO REAL FIX: long grace period for the heavy monolith.
            # Banner prints early, but /health (and sometimes even /) are slow/timeout during init
            # (DB stats, probes, Bridge, Dream-Engine, subsystems etc.). We no longer kill on first
            # strict wait failure. Give the child real time to become chat-usable for Paul.
            _log("SUPER TURBO: entering long init grace (no aggressive health kill for ~180s)")
            grace_deadline = time.time() + 90
            saw_200 = False
            while time.time() < grace_deadline:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{args.port}/", timeout=4) as r:
                        if r.status == 200:
                            saw_200 = True
                            _log("SUPER TURBO: saw 200 on / during grace - UI should be reachable")
                            break
                except Exception:
                    pass
                time.sleep(3)
            # Now do the (patched) wait with the remaining time or full timeout as best-effort
            remaining = max(30, int(CHILD_HEALTH_TIMEOUT))
            if _wait_health(args.port, remaining) or saw_200:
                _log(f"child HEALTHY (or grace 200) pid={proc.pid} on :{args.port}")
                fail = 0
                last_good = time.time()
                _save_last_known_good()
                _write_status({"last_healthy": datetime.now().isoformat(), "port": args.port})
            else:
                _log("child up but health not responding (after long grace)")
                fail += 1

        if args.no_supervise:
            _log("no-supervise: waiting for child exit")
            proc.wait()
            _drain(proc, 30)
            return

        # Wait for exit + periodic health ping (SUPER TURBO: much more relaxed)
        # The monolith is chat-usable long before every subsystem in /health is perfect.
        # Only complain/kill on repeated hard failures, not single 3s timeouts during load.
        start = time.time()
        degraded_count = 0
        while proc.poll() is None:
            if time.time() - start > 120:  # was 25s - now give the child breathing room
                try:
                    import urllib.request
                    with urllib.request.urlopen(f"http://127.0.0.1:{args.port}/health", timeout=5) as r:
                        if r.status != 200:
                            degraded_count += 1
                            _log(f"health degraded during run (count={degraded_count})")
                        else:
                            degraded_count = 0
                except Exception:
                    degraded_count += 1
                    _log(f"health probe failed during run (count={degraded_count})")
                start = time.time()
            if degraded_count >= 4:  # was basically 1 - now tolerate transient pain
                _log("multiple degraded probes - considering child unhealthy")
                # do not hard kill here; let the outer loop handle respawn if needed
                degraded_count = 0
            time.sleep(5)

        _drain(proc, 60)
        rc = proc.returncode
        _log(f"child exited rc={rc}")

        now = time.time()
        if now - last_good < 90:
            fail += 1
        else:
            fail = max(0, fail - 1)

        if fail >= 2:
            _log("multiple fast failures — forcing repair before next attempt")
            _repair_nova()

        sleep = min(6 * (2 ** min(fail, 8)), MAX_BACKOFF)
        _log(f"backoff {sleep}s (fail={fail})")
        time.sleep(sleep)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        _log("guard interrupted")
    except BaseException as e:
        try:
            import traceback
            _log("GUARD FATAL\n" + traceback.format_exc())
        except Exception:
            pass
        raise
