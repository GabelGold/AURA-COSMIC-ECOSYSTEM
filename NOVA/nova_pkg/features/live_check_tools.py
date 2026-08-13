"""Tools: system.live_check + approval.sticky."""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CAP_RISK_MEDIUM, CapResult
from nova_pkg.core.tools_base import CapabilityTool


class LiveCheckTool(CapabilityTool):
    name = "system.live_check"
    description = (
        "Live-Check: full|restart|cache|ui|status — Server/UI/Cache frisch machen."
    )
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "action": "full|restart|cache|ui|status",
        "restart": "true bei full optional erzwingen",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.live_check import run_action

        action = str(args.get("action") or "full")
        restart = str(args.get("restart") or "").lower() in ("1", "true", "yes", "ja")
        # full = cache+ui; restart only if explicitly requested (or action=restart)
        r = run_action(action, self.memory, restart=restart)
        ok = bool(r.get("ok", True)) if "ok" in r else True
        if r.get("error"):
            ok = False
        return CapResult(ok, output=r, summary=str(r.get("line") or r.get("error") or action)[:200])


class StickyApprovalTool(CapabilityTool):
    name = "approval.sticky"
    description = "Dauerhafte Tool-Freigaben (tool_trust allow): list|add|remove|clear."
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "action": "list|add|remove|clear",
        "tool": "Tool-Name",
        "scope": "default *",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core import live_check as lc

        if self.memory is None:
            return CapResult(False, error="kein memory")
        action = str(args.get("action") or "list").lower()
        tool = str(args.get("tool") or "")
        scope = str(args.get("scope") or "*")
        if action == "list":
            r = lc.sticky_list(self.memory)
        elif action == "add":
            r = lc.sticky_add(self.memory, tool, scope)
        elif action == "remove":
            r = lc.sticky_remove(self.memory, tool, scope)
        elif action == "clear":
            r = lc.sticky_clear(self.memory)
        else:
            return CapResult(False, error="list|add|remove|clear")
        return CapResult(bool(r.get("ok", True)), output=r, summary=str(r.get("line") or "")[:160])


LIVE_CHECK_TOOLS = {
    LiveCheckTool.name: LiveCheckTool,
    StickyApprovalTool.name: StickyApprovalTool,
}

__all__ = ["LiveCheckTool", "StickyApprovalTool", "LIVE_CHECK_TOOLS"]
