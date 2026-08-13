"""Partner + Destiny self-build capability tools."""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CAP_RISK_MEDIUM, CapResult
from nova_pkg.core.tools_base import CapabilityTool


class PartnerEnableTool(CapabilityTool):
    name = "partner.enable"
    description = "Partner-Modus AN: reden wie mit Grok, weniger Floskeln, Agent-Tiefe, Destiny."
    risk = CAP_RISK_MEDIUM
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.partner_bridge import enable_partner_mode

        r = enable_partner_mode(self.memory)
        return CapResult(True, output=r, summary=r["line"])


class PartnerStatusTool(CapabilityTool):
    name = "partner.status"
    description = "Status Partner-Bridge, Destiny-DNA, Growth-Module, ehrliche Limits."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.partner_bridge import status

        r = status(self.memory)
        return CapResult(True, output=r, summary=r["line"])


class PartnerWhyTool(CapabilityTool):
    name = "partner.why_not_grok"
    description = "Warum Nova früher nicht wie Grok wirkte — und was jetzt greift."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.partner_bridge import why_not_like_grok_yet

        r = why_not_like_grok_yet()
        return CapResult(True, output=r, summary=r["line"])


class DestinyDnaTool(CapabilityTool):
    name = "destiny.dna"
    description = "Destiny-Cores laden/anzeigen (DNA für Selbstbau)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.partner_bridge import load_destiny_dna

        r = load_destiny_dna()
        return CapResult(True, output=r, summary=r["line"])


class DestinySelfBuildTool(CapabilityTool):
    name = "destiny.self_build"
    description = "Nova baut sich weiter: Growth-Modul aus Topic + Destiny-DNA."
    risk = CAP_RISK_MEDIUM
    args_schema = {"topic": "Woran wachsen?", "write": "true|false"}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.partner_bridge import propose_self_build

        topic = str(args.get("topic") or "partner_chat_depth")
        write = str(args.get("write") or "true").lower() not in ("0", "false", "no")
        r = propose_self_build(topic, apply_write=write)
        return CapResult(True, output=r, summary=r["line"])


class DestinyGrowthListTool(CapabilityTool):
    name = "destiny.growth_list"
    description = "Liste selbst erzeugter Growth-Module."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.partner_bridge import list_growth

        r = list_growth()
        return CapResult(
            True, output=r, summary=f"{r['count']} Growth-Module in {r['dir']}"
        )


class DestinyConnectTool(CapabilityTool):
    name = "destiny.connect"
    description = (
        "Destiny als Memory-Layer in Nova verdrahten "
        "(Root F:\\Projektmappe\\destiny_system, destiny_memory.sqlite, Facts)."
    )
    risk = CAP_RISK_MEDIUM
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        import sys
        from pathlib import Path

        root = Path(r"C:\Users\cschm\NOVA")
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from core.destiny_layer import connect

        r = connect()
        return CapResult(bool(r.get("ok")), output=r, summary=r.get("line", "destiny.connect"))


class DestinyMemoryStatusTool(CapabilityTool):
    name = "destiny.memory_status"
    description = "Status Destiny Memory-Layer (Root, DB-Stats, DNA, last connect)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        import sys
        from pathlib import Path

        root = Path(r"C:\Users\cschm\NOVA")
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from core.destiny_layer import status

        r = status()
        return CapResult(bool(r.get("ok")), output=r, summary=r.get("line", "destiny.memory_status"))


class DestinyRecallTool(CapabilityTool):
    name = "destiny.recall"
    description = "Aus Destiny-Memory abrufen (global_facts + agent_memories)."
    risk = CAP_RISK_LOW
    args_schema = {"query": "Suchtext (optional)", "limit": "max Treffer"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        import sys
        from pathlib import Path

        root = Path(r"C:\Users\cschm\NOVA")
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from core.destiny_layer import recall

        q = str(args.get("query") or "")
        try:
            limit = max(1, min(50, int(args.get("limit", 12))))
        except (TypeError, ValueError):
            limit = 12
        r = recall(q, limit=limit)
        return CapResult(bool(r.get("ok")), output=r, summary=r.get("line", "destiny.recall"))


PARTNER_TOOL_CLASSES = [
    PartnerEnableTool,
    PartnerStatusTool,
    PartnerWhyTool,
    DestinyDnaTool,
    DestinySelfBuildTool,
    DestinyGrowthListTool,
    DestinyConnectTool,
    DestinyMemoryStatusTool,
    DestinyRecallTool,
]
PARTNER_TOOLS = {c.name: c for c in PARTNER_TOOL_CLASSES}

__all__ = ["PARTNER_TOOLS", "PARTNER_TOOL_CLASSES"] + [
    c.__name__ for c in PARTNER_TOOL_CLASSES
]
