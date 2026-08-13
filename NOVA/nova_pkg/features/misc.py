"""
nova_pkg.features.misc — extracted capability tools (misc.*).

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


class ShellExecTool(CapabilityTool):
    name = "shell.exec"
    description = "Befehl ausführen (cmd oder pwsh). Sandbox optional (Job Object, RAM+CPU+Time-Limits)."
    risk = CAP_RISK_CRITICAL
    args_schema = {"command": "Befehlszeile", "shell": "'cmd'|'pwsh', default cmd",
                   "cwd": "optional", "timeout": "Sekunden, default 30",
                   "sandbox": "optional bool — Job Object mit Limits (default false)",
                   "memory_mb": "Sandbox-RAM-Limit MB (default 512)"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        cmd = args.get("command", "").strip()
        if not cmd:
            return CapResult(False, error="command fehlt")
        shell_kind = (args.get("shell") or "cmd").lower()
        cwd = args.get("cwd") or None
        timeout = int(args.get("timeout") or 30)
        use_sandbox = bool(args.get("sandbox"))
        if not use_sandbox and self.memory is not None:
            try:
                d = (self.memory.get_config("shell_exec_sandbox_default", "0")
                     or "0").strip().lower()
                use_sandbox = d in ("1", "true", "on", "yes")
            except Exception:
                pass
        memory_mb = int(args.get("memory_mb") or 512)
        try:
            if shell_kind in ("pwsh", "powershell", "ps"):
                argv = ["powershell.exe", "-NoProfile", "-NonInteractive",
                        "-Command", cmd]
            else:
                argv = ["cmd.exe", "/c", cmd]
            # CREATE_NO_WINDOW = 0x08000000 — Konsole bleibt versteckt
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            sandbox_info: Optional[Dict[str, Any]] = None
            job_handle = None
            if use_sandbox:
                job_handle = _make_sandboxed_job(memory_mb=memory_mb, time_limit_sec=timeout)
                if job_handle is None:
                    sandbox_info = {"applied": False, "reason": "Job-Object-Erzeugung fehlgeschlagen"}
                else:
                    sandbox_info = {"applied": True, "memory_mb": memory_mb,
                                    "time_limit_sec": timeout}
            # Process starten (NICHT suspended — race-window winzig, JobObject killt notfalls)
            p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, cwd=cwd, creationflags=creationflags,
                                 encoding="utf-8", errors="replace")
            if use_sandbox and job_handle and sys.platform == "win32":
                try:
                    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
                    OpenProcess = kernel32.OpenProcess
                    PROCESS_ALL_ACCESS = 0x1F0FFF
                    proc_handle = OpenProcess(PROCESS_ALL_ACCESS, False, p.pid)
                    if proc_handle:
                        kernel32.AssignProcessToJobObject(job_handle, proc_handle)
                        kernel32.CloseHandle(proc_handle)
                except Exception as exc:
                    if sandbox_info:
                        sandbox_info["assign_error"] = str(exc)
            try:
                stdout, stderr = p.communicate(timeout=timeout)
                returncode = p.returncode
            except subprocess.TimeoutExpired:
                p.kill()
                stdout, stderr = p.communicate()
                returncode = -1
            finally:
                if job_handle:
                    try:
                        ctypes.windll.kernel32.CloseHandle(job_handle)  # type: ignore[attr-defined]
                    except Exception:
                        pass
            output_dict: Dict[str, Any] = {
                "stdout": _cap_truncate(stdout or "", 5000),
                "stderr": _cap_truncate(stderr or "", 2000),
                "returncode": returncode,
            }
            if sandbox_info:
                output_dict["sandbox"] = sandbox_info
            return CapResult(returncode == 0,
                             output=output_dict,
                             summary="exit=" + str(returncode) + " (" + shell_kind + ")" +
                                     (" 🔒 sandboxed" if (use_sandbox and sandbox_info and
                                                          sandbox_info.get("applied")) else ""),
                             error=None if returncode == 0 else "exit code " + str(returncode))
        except subprocess.TimeoutExpired:
            return CapResult(False, error="Timeout nach " + str(timeout) + "s")
        except Exception as exc:
            return CapResult(False, error=str(exc))

class ProcessListTool(CapabilityTool):
    name = "process.list"
    description = "Laufende Prozesse auflisten (Name, PID, RAM, CPU-Zeit)."
    risk = CAP_RISK_LOW
    args_schema = {"name_filter": "optional Name-Substring"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        flt = (args.get("name_filter") or "").lower()
        try:
            argv = ["powershell.exe", "-NoProfile", "-Command",
                    "Get-Process | Select-Object Id,ProcessName,@{N='CPU';E={[math]::Round($_.CPU,1)}},"
                    "@{N='RAM_MB';E={[math]::Round($_.WorkingSet64/1MB,1)}} | ConvertTo-Json"]
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            p = subprocess.run(argv, capture_output=True, text=True,
                               timeout=15, creationflags=creationflags,
                               encoding="utf-8", errors="replace")
            data = json.loads(p.stdout) if p.stdout else []
            if not isinstance(data, list):
                data = [data]
            if flt:
                data = [d for d in data
                        if flt in str(d.get("ProcessName", "")).lower()]
            return CapResult(True, output=data,
                             summary=str(len(data)) + " Prozesse",
                             meta={"count": len(data), "filter": flt})
        except Exception as exc:
            return CapResult(False, error=str(exc))

class ProcessKillTool(CapabilityTool):
    name = "process.kill"
    description = "Prozess per PID beenden."
    risk = CAP_RISK_HIGH
    args_schema = {"pid": "Process-ID"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            pid = int(args.get("pid", 0))
            if pid <= 0:
                return CapResult(False, error="ungültige PID")
            # Schutz vor eigenem PID
            if pid == os.getpid():
                return CapResult(False, error="Würde NOVAs eigenen Prozess killen")
            argv = ["taskkill.exe", "/F", "/PID", str(pid)]
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            p = subprocess.run(argv, capture_output=True, text=True,
                               timeout=10, creationflags=creationflags,
                               encoding="utf-8", errors="replace")
            return CapResult(p.returncode == 0,
                             output={"stdout": p.stdout, "returncode": p.returncode},
                             summary="kill PID " + str(pid) + " → " + ("ok" if p.returncode == 0 else "fail"),
                             error=None if p.returncode == 0 else p.stderr or "kill failed")
        except Exception as exc:
            return CapResult(False, error=str(exc))

class BrowserOpenTool(CapabilityTool):
    name = "browser.open"
    description = (
        "URL im Standard-Browser öffnen (YouTube, Google, beliebige Seite). "
        "Zuverlässig unter Windows — kein web.automate nötig.")
    risk = CAP_RISK_LOW
    args_schema = {
        "url": "https://... oder youtube.com",
        "label": "optional — Anzeigename für die Antwort",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        url = str(args.get("url") or "").strip()
        label = str(args.get("label") or "").strip()
        if str(args.get("dry_run") or "").lower() in ("1", "true", "yes"):
            return CapResult(
                True,
                output={"url": url, "opened": False, "dry_run": True},
                summary="✓ Browser-Intent erkannt (dry-run, kein Fenster).",
            )
        ok, info = _open_url_in_browser(url)
        if not ok:
            return CapResult(False, error="Browser konnte nicht öffnen: " + info)
        if "übersprungen" in info:
            return CapResult(
                True,
                output={"url": url, "opened": False, "rate_limited": True},
                summary="✓ Browser bereits kürzlich geöffnet — kein neues Fenster.",
            )
        name = label or info
        return CapResult(
            True,
            output={"url": info, "opened": True},
            summary="✓ " + name + " geöffnet im Browser.",
        )

class AppOpenTool(CapabilityTool):
    name = "app.open"
    description = "Programm oder Datei mit Standard-App öffnen."
    risk = CAP_RISK_CRITICAL
    args_schema = {"target": "Pfad oder Programm-Name (z.B. 'notepad', 'explorer.exe', 'C:\\foo.pdf')",
                   "args": "optional, Liste von Argumenten"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        target = args.get("target", "").strip()
        if not target:
            return CapResult(False, error="target fehlt")
        extra = args.get("args") or []
        if isinstance(extra, str):
            extra = [extra]
        try:
            argv = [target] + list(extra)
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            # DETACHED — wir warten nicht
            subprocess.Popen(argv, creationflags=creationflags | 0x00000008,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, shell=False)
            return CapResult(True, summary="Started: " + target,
                             meta={"target": target, "args": extra})
        except FileNotFoundError:
            # Try shell=True für PATH-Lookup
            try:
                subprocess.Popen(" ".join([target] + list(extra)),
                                 shell=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return CapResult(True, summary="Started (shell): " + target)
            except Exception as exc:
                return CapResult(False, error=str(exc))
        except Exception as exc:
            return CapResult(False, error=str(exc))


# ── Tools: Web / Network ──────────────────────────────────────────────────

class ClipboardReadTool(CapabilityTool):
    name = "clipboard.read"
    description = "Inhalt der Zwischenablage lesen."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            argv = ["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard"]
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            p = subprocess.run(argv, capture_output=True, text=True,
                               timeout=10, creationflags=creationflags,
                               encoding="utf-8", errors="replace")
            return CapResult(p.returncode == 0,
                             output=p.stdout,
                             summary=str(len(p.stdout)) + " chars from clipboard",
                             error=None if p.returncode == 0 else p.stderr)
        except Exception as exc:
            return CapResult(False, error=str(exc))

class ClipboardWriteTool(CapabilityTool):
    name = "clipboard.write"
    description = "Text in Zwischenablage schreiben."
    risk = CAP_RISK_MEDIUM
    args_schema = {"text": "Inhalt"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        # 2026-05-31 Runde 41 Achse G: vorher crashte PowerShell-
        # `Set-Clipboard -Value $input` mit empty text ("der Wert darf
        # nicht null sein"). Validation vorne raus.
        text = args.get("text")
        if text is None or text == "":
            return CapResult(False, error="text pflicht (nicht leer)")
        text = str(text)
        try:
            argv = ["powershell.exe", "-NoProfile", "-Command", "Set-Clipboard -Value $input"]
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            p = subprocess.run(argv, input=text, capture_output=True, text=True,
                               timeout=10, creationflags=creationflags,
                               encoding="utf-8", errors="replace")
            return CapResult(p.returncode == 0,
                             summary=str(len(text)) + " chars → clipboard",
                             error=None if p.returncode == 0 else
                             (p.stderr[:200] if p.stderr else
                              "exit " + str(p.returncode)))
        except Exception as exc:
            return CapResult(False, error=str(exc))

class NetPingTool(CapabilityTool):
    name = "net.ping"
    description = "Host pingen (4 Pakete)."
    risk = CAP_RISK_LOW
    args_schema = {"host": "Hostname oder IP"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        host = args.get("host", "").strip()
        if not host:
            return CapResult(False, error="host fehlt")
        # net.ping läuft auch offline (LAN/Localhost), aber bei externen Hosts macht's Sinn zu prüfen
        try:
            argv = ["ping", "-n", "4", host] if sys.platform == "win32" else ["ping", "-c", "4", host]
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            p = subprocess.run(argv, capture_output=True, text=True,
                               timeout=15, creationflags=creationflags,
                               encoding="utf-8", errors="replace")
            return CapResult(p.returncode == 0,
                             output=p.stdout,
                             summary=("erreichbar" if p.returncode == 0 else "nicht erreichbar"))
        except Exception as exc:
            return CapResult(False, error=str(exc))

class NetStatusTool(CapabilityTool):
    name = "net.status"
    description = "Zeigt Online/Offline-Status + welche Services erreichbar sind."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        online = has_internet(force_recheck=True)
        info = {
            "online": online,
            "internet_check": "TCP 1.1.1.1:53" if online else "alle Probes fehlgeschlagen",
            "ollama_local": _http_probe("http://127.0.0.1:11434/api/tags"),
            "anthropic_key_set": bool(os.environ.get("ANTHROPIC_API_KEY", "")),
            "openai_key_set": bool(os.environ.get("OPENAI_API_KEY", "")),
        }
        info["chat_capable_offline"] = info["ollama_local"]
        info["chat_capable_with_cloud"] = online and (info["anthropic_key_set"] or info["openai_key_set"])
        summary = ("🟢 Online" if online else "🔴 Offline") + " · Ollama " + \
                  ("✓" if info["ollama_local"] else "✗") + \
                  " · Chat verfügbar: " + ("ja (lokal)" if info["chat_capable_offline"] else "nein")
        return CapResult(True, output=info, summary=summary)

class EnvGetTool(CapabilityTool):
    name = "env.get"
    description = "Umgebungsvariable lesen (oder alle, wenn key leer)."
    risk = CAP_RISK_LOW
    args_schema = {"key": "optional Variablen-Name"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        key = args.get("key", "").strip()
        try:
            if key:
                val = os.environ.get(key)
                return CapResult(True, output={key: val},
                                 summary=key + "=" + (val[:60] + "..." if val and len(val) > 60 else (val or "<unset>")))
            # alle (gefiltert auf nicht-sensitive)
            sensitive = ("PASS", "TOKEN", "SECRET", "KEY", "PWD")
            out = {k: v for k, v in os.environ.items()
                   if not any(s in k.upper() for s in sensitive)}
            return CapResult(True, output=out,
                             summary=str(len(out)) + " env vars (sensitive removed)")
        except Exception as exc:
            return CapResult(False, error=str(exc))


# ── Memory-backed Tools (brauchen NovaMemory-Referenz) ────────────────────
# Diese werden dynamisch in serve_http registriert weil sie auf memory zugreifen.

class FolderWatchAddTool(_MemoryBackedTool):
    name = "folder.watch"
    description = "Ordner zum Briefkasten hinzufügen (Watchman scannt periodisch)."
    risk = CAP_RISK_MEDIUM
    args_schema = {"path": "Ordner", "pattern": "optional glob, default *.pdf",
                   "auto_classify": "optional bool, default true",
                   "note": "optional"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        p = args.get("path", "").strip()
        if not p:
            return CapResult(False, error="path nötig")
        path = _cap_resolve_path(p)
        if not path.is_dir():
            return CapResult(False, error="kein Verzeichnis: " + str(path))
        pat = args.get("pattern") or "*"
        ac = bool(args.get("auto_classify", True))
        note = args.get("note") or ""
        wid = self.memory.add_folder_watch(str(path), pat, ac, note)
        return CapResult(True, output={"watch_id": wid, "path": str(path),
                                       "pattern": pat, "auto_classify": ac},
                         summary="Briefkasten #" + str(wid) + ": " + str(path))

class FolderWatchListTool(_MemoryBackedTool):
    name = "folder.list"
    description = "Alle überwachten Ordner listen."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        rows = self.memory.list_folder_watches()
        return CapResult(True, output=rows, summary=str(len(rows)) + " Watches")

class FolderWatchRemoveTool(_MemoryBackedTool):
    name = "folder.unwatch"
    description = "Briefkasten-Eintrag entfernen."
    risk = CAP_RISK_MEDIUM
    args_schema = {"id": "Watch-ID"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            wid = int(args.get("id", 0))
        except (TypeError, ValueError):
            return CapResult(False, error="id muss Zahl sein")
        ok = self.memory.remove_folder_watch(wid)
        return CapResult(ok, summary=("entfernt #" + str(wid)) if ok else "nicht gefunden")

__all__ = ['ShellExecTool', 'ProcessListTool', 'ProcessKillTool', 'BrowserOpenTool', 'AppOpenTool', 'ClipboardReadTool', 'ClipboardWriteTool', 'NetPingTool', 'NetStatusTool', 'EnvGetTool', 'FolderWatchAddTool', 'FolderWatchListTool', 'FolderWatchRemoveTool']
