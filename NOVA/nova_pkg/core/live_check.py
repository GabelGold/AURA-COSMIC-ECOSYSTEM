"""
nova_pkg.core.live_check — one-shot: status, cache, UI reload, restart, sticky trust.

Goal: what is in code is what you see. No ghost UI.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

NOVA_ROOT = Path(r"C:\Users\cschm\NOVA")
_SERVER_STARTED_AT = time.time()
_UI_VERSION: str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_ui_version() -> str:
    return _UI_VERSION


def bump_ui_version(memory: Any = None) -> str:
    global _UI_VERSION
    _UI_VERSION = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    try:
        if memory is not None and hasattr(memory, "set_config"):
            memory.set_config("ui_version", _UI_VERSION)
    except Exception:
        pass
    return _UI_VERSION


def status(memory: Any = None) -> Dict[str, Any]:
    ui = _UI_VERSION
    try:
        if memory is not None and hasattr(memory, "get_config"):
            ui = memory.get_config("ui_version", ui) or ui
    except Exception:
        pass
    health: Dict[str, Any] = {}
    try:
        from nova_pkg.core.single_instance import probe_health

        health = probe_health(timeout=1.5) or {}
    except Exception as exc:
        health = {"ok": False, "error": str(exc)[:120]}
    return {
        "server": "running",
        "pid": os.getpid(),
        "uptime_sec": int(time.time() - _SERVER_STARTED_AT),
        "ui_version": ui,
        "single_instance": True,
        "health": health,
        "ts": _now(),
        "line": f"Server PID {os.getpid()} · UI {ui} · health={health.get('ok')}",
    }


def reset_cache(memory: Any = None) -> Dict[str, Any]:
    """Reload templates, bump version, clear light caches."""
    actions: List[str] = []
    errors: List[str] = []
    try:
        from nova_pkg.ui import bind_templates_to_monolith

        n = bind_templates_to_monolith()
        actions.append(f"templates_bound={n}")
    except Exception as exc:
        errors.append(f"templates:{exc}")
    try:
        from nova_pkg.ui.help_system import install_help_into_monolith

        install_help_into_monolith()
        actions.append("help_reinstalled")
    except Exception as exc:
        errors.append(f"help:{exc}")
    try:
        from nova_pkg.ui.live_check_routes import install_live_check_routes

        install_live_check_routes()
        actions.append("live_check_routes")
    except Exception as exc:
        errors.append(f"live_routes:{exc}")
    try:
        import importlib

        import nova_pkg.monolith as mono
        import nova_pkg.ultimate.catalog as ult_cat
        import nova_pkg.ultimate.layout as ult_lay
        import nova_pkg.ultimate.service as ult_svc
        import nova_pkg.ultimate.routes as ult_routes

        importlib.reload(ult_cat)
        importlib.reload(ult_lay)
        importlib.reload(ult_svc)
        importlib.reload(ult_routes)

        Handler = getattr(mono, "_NovaHTTPHandler", None)
        if Handler is not None:
            Handler._ultimate_get = False
            Handler._ultimate_post = False
            # drop cached prev so reinstall chains on current do_GET
            if getattr(Handler, "_ultimate_prev_get", None):
                Handler.do_GET = Handler._ultimate_prev_get  # type: ignore
                delattr(Handler, "_ultimate_prev_get")
            if getattr(Handler, "_ultimate_prev_post", None):
                Handler.do_POST = Handler._ultimate_prev_post  # type: ignore
                delattr(Handler, "_ultimate_prev_post")
        ult_routes.install_ultimate_routes()
        actions.append("ultimate_routes")
    except Exception as exc:
        errors.append(f"ultimate:{exc}")
    try:
        from nova_pkg.core.partner_bridge import install_fast_talk_gate

        install_fast_talk_gate()
        actions.append("partner_gate")
    except Exception:
        pass
    try:
        # embed cache if present
        from nova_pkg.core import embed_cache as ec

        if hasattr(ec, "clear_global"):
            ec.clear_global()
            actions.append("embed_cache_cleared")
        elif hasattr(ec, "EmbedCache"):
            pass
    except Exception:
        pass
    ver = bump_ui_version(memory)
    actions.append(f"ui_version={ver}")
    # sync chat html from monolith source if tool available
    try:
        sync = NOVA_ROOT / "tools" / "_sync_chat_html.py"
        if sync.is_file():
            subprocess.run(
                [sys.executable, str(sync)],
                cwd=str(NOVA_ROOT),
                capture_output=True,
                timeout=30,
            )
            actions.append("chat_html_synced")
            from nova_pkg.ui import bind_templates_to_monolith

            bind_templates_to_monolith()
            actions.append("templates_rebound")
    except Exception as exc:
        errors.append(f"sync:{exc}")
    return {
        "ok": not errors,
        "cache": "cleared",
        "actions": actions,
        "errors": errors,
        "ui_version": ver,
        "line": "Cache/Templates geleert · Version " + ver,
    }


def refresh_ui(memory: Any = None) -> Dict[str, Any]:
    r = reset_cache(memory)
    r["ui"] = "refreshed"
    r["line"] = "UI neu geladen · " + r.get("ui_version", "")
    return r


def schedule_restart(*, delay_sec: float = 1.2) -> Dict[str, Any]:
    """
    Spawn Ensure-Nova-SingleInstance -Restart, then exit this process.
    Safe: detached child, does not leave dual serve if Ensure works.
    """
    ensure = NOVA_ROOT / "tools" / "Ensure-Nova-SingleInstance.ps1"
    if not ensure.is_file():
        return {
            "ok": False,
            "error": f"missing {ensure}",
            "line": "Restart-Skript fehlt",
        }

    def _go() -> None:
        time.sleep(delay_sec)
        try:
            flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            if sys.platform == "win32":
                subprocess.Popen(
                    [
                        "powershell",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(ensure),
                        "-Restart",
                    ],
                    cwd=str(NOVA_ROOT),
                    creationflags=flags,
                    close_fds=True,
                )
            else:
                subprocess.Popen(
                    ["bash", "-c", f"sleep 1; cd {NOVA_ROOT} && python nova.py --serve"],
                    start_new_session=True,
                )
        except Exception:
            pass
        # Die so Ensure can kill or we exit clean
        try:
            time.sleep(0.5)
            os._exit(0)
        except Exception:
            pass

    threading.Thread(target=_go, daemon=True, name="nova-live-restart").start()
    return {
        "ok": True,
        "server": "restart_scheduled",
        "pid": os.getpid(),
        "line": "Neustart in ~2s (Ensure-Nova-SingleInstance -Restart)",
        "hint": "Warte 20–60s, dann Browser öffnen. Kein manuelles PowerShell nötig.",
    }


def sticky_list(memory: Any) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    try:
        if memory is not None and hasattr(memory, "list_trust"):
            rows = [
                r
                for r in (memory.list_trust() or [])
                if str(r.get("decision") or "") == "allow"
            ]
    except Exception as exc:
        return {"ok": False, "error": str(exc), "approvals": []}
    return {
        "ok": True,
        "approvals": rows,
        "count": len(rows),
        "line": f"{len(rows)} sticky Freigaben (tool_trust allow)",
    }


def sticky_add(memory: Any, tool: str, scope: str = "*") -> Dict[str, Any]:
    tool = (tool or "").strip()
    if not tool:
        return {"ok": False, "error": "tool fehlt"}
    try:
        memory.set_trust(tool, "allow", scope or "*", note="sticky via live_check")
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "tool": tool,
        "scope": scope or "*",
        "sticky": True,
        "line": f"Sticky: {tool} dauerhaft erlaubt",
    }


def sticky_remove(memory: Any, tool: str, scope: str = "*") -> Dict[str, Any]:
    tool = (tool or "").strip()
    if not tool:
        return {"ok": False, "error": "tool fehlt"}
    try:
        memory.remove_trust(tool, scope or "*")
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "tool": tool,
        "sticky": False,
        "line": f"Sticky entfernt: {tool}",
    }


def sticky_clear(memory: Any) -> Dict[str, Any]:
    removed = 0
    try:
        for r in memory.list_trust() or []:
            if r.get("decision") == "allow":
                if memory.remove_trust(r.get("tool") or "", r.get("scope") or "*"):
                    removed += 1
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "cleared": removed, "line": f"{removed} sticky Freigaben gelöscht"}


def full_live_check(memory: Any = None, *, do_restart: bool = False) -> Dict[str, Any]:
    out = {
        "ts": _now(),
        "cache": reset_cache(memory),
        "ui": refresh_ui(memory),
        "status": status(memory),
        "sticky": sticky_list(memory) if memory is not None else {"approvals": []},
        "restart": None,
    }
    if do_restart:
        out["restart"] = schedule_restart()
    out["ok"] = bool(out["cache"].get("ok", True))
    out["line"] = (
        "Alles frisch: Cache/UI " + str(out["cache"].get("ui_version")) + ". "
        + (
            "Server startet neu — warte, dann Seite öffnen."
            if do_restart
            else "Hard-Reload im Browser (Strg+F5) oder /live_check öffnen."
        )
    )
    out["open"] = "http://127.0.0.1:18791/live_check"
    return out


def run_action(
    action: str,
    memory: Any = None,
    *,
    tool: str = "",
    scope: str = "*",
    restart: bool = False,
) -> Dict[str, Any]:
    a = (action or "status").strip().lower()
    if a in ("full", "all", "frisch"):
        return full_live_check(memory, do_restart=restart or a == "full")
    if a == "restart":
        return schedule_restart()
    if a == "cache":
        return reset_cache(memory)
    if a in ("ui", "refresh_ui"):
        return refresh_ui(memory)
    if a == "status":
        return status(memory)
    if a in ("sticky_list", "sticky"):
        return sticky_list(memory)
    if a == "sticky_add":
        return sticky_add(memory, tool, scope)
    if a == "sticky_remove":
        return sticky_remove(memory, tool, scope)
    if a == "sticky_clear":
        return sticky_clear(memory)
    return {"ok": False, "error": f"unknown action: {action}"}


__all__ = [
    "status",
    "reset_cache",
    "refresh_ui",
    "schedule_restart",
    "full_live_check",
    "run_action",
    "get_ui_version",
    "bump_ui_version",
    "sticky_list",
    "sticky_add",
    "sticky_remove",
    "sticky_clear",
]
