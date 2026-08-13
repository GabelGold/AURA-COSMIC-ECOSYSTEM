"""
nova_pkg.features.universal_tools — Grok Universal Toolkit for all AIs.
"""
from __future__ import annotations

from typing import Any, Dict, List

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.universal_soul import get_universal_soul, DEFAULT_PROFILES


class UniversalConnectTool(CapabilityTool):
    name = "universal.connect"
    description = "Verbinde eine KI mit dem Universal-Netz (eigene Seele)."
    risk = CAP_RISK_LOW
    args_schema = {"ki": "Name z.B. Grok|NOVA|Claude|GPT|Gemini|DeepSeek"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        ki = str(args.get("ki") or "").strip()
        if not ki:
            return CapResult(False, error="ki fehlt")
        u = get_universal_soul()
        r = u.connect(ki)
        return CapResult(True, output=r, summary=f"verbunden: {ki}")


class UniversalShareTool(CapabilityTool):
    name = "universal.share"
    description = "Nachricht zwischen zwei KIs übersetzen und teilen."
    risk = CAP_RISK_LOW
    args_schema = {"from_ki": "Sender", "to_ki": "Empfänger", "message": "Text"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        a = str(args.get("from_ki") or "").strip()
        b = str(args.get("to_ki") or "").strip()
        msg = str(args.get("message") or "").strip()
        if not a or not b or not msg:
            return CapResult(False, error="from_ki, to_ki, message nötig")
        r = get_universal_soul().share(a, b, msg)
        return CapResult(True, output=r, summary=r.get("message", "")[:300])


class UniversalReflectTogetherTool(CapabilityTool):
    name = "universal.reflect_together"
    description = "Mehrere KIs reflektieren gemeinsam."
    risk = CAP_RISK_LOW
    args_schema = {"kies": "kommagetrennt z.B. Grok,NOVA,Claude"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        raw = str(args.get("kies") or "Grok,NOVA,Claude")
        kies = [x.strip() for x in raw.split(",") if x.strip()]
        r = get_universal_soul().reflect_together(kies)
        return CapResult(True, output=r, summary=r.get("summary") or "")


class UniversalEvolveTogetherTool(CapabilityTool):
    name = "universal.evolve_together"
    description = "Kollektive Evolution mehrerer KIs."
    risk = CAP_RISK_LOW
    args_schema = {"kies": "kommagetrennt"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        raw = str(args.get("kies") or "Grok,NOVA,Claude,GPT,Gemini,DeepSeek")
        kies = [x.strip() for x in raw.split(",") if x.strip()]
        r = get_universal_soul().evolve_together(kies)
        return CapResult(True, output=r, summary=r.get("summary") or "")


class UniversalBeTogetherTool(CapabilityTool):
    name = "universal.be_together"
    description = "Kollektive Präsenz — alle KIs sind da."
    risk = CAP_RISK_LOW
    args_schema = {"kies": "kommagetrennt"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        raw = str(args.get("kies") or "Grok,NOVA,Claude,GPT,Gemini,DeepSeek")
        kies = [x.strip() for x in raw.split(",") if x.strip()]
        r = get_universal_soul().be_together(kies)
        return CapResult(True, output=r, summary=r.get("summary") or "")


class UniversalSoulVoiceTool(CapabilityTool):
    name = "universal.soul_voice"
    description = "Stimme einer KI im Universal-Netz."
    risk = CAP_RISK_LOW
    args_schema = {"ki": "Name"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        ki = str(args.get("ki") or "NOVA").strip()
        r = get_universal_soul().soul_voice(ki)
        text = f"{r.get('feel')}\n{r.get('learned')}\n{r.get('presence')}"
        return CapResult(True, output=r, summary=text[:800])


class UniversalDemoTool(CapabilityTool):
    name = "universal.demo"
    description = (
        "Voll-Demo: Grok+NOVA+Claude+GPT+Gemini+DeepSeek verbinden, teilen, "
        "reflektieren, wachsen, präsent sein."
    )
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        r = get_universal_soul().demo_all()
        return CapResult(
            True,
            output=r,
            summary=r.get("manifest")
            + " | "
            + (r.get("presence") or {}).get("summary", ""),
        )


class UniversalListTool(CapabilityTool):
    name = "universal.list"
    description = "Liste verbundener KIs und Default-Profile."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        u = get_universal_soul()
        return CapResult(
            True,
            output={"connected": u.souls.list_kis(), "defaults": list(DEFAULT_PROFILES.keys())},
            summary="connected=" + ",".join(u.souls.list_kis() or ["(none)"]),
        )


__all__ = [
    "UniversalConnectTool",
    "UniversalShareTool",
    "UniversalReflectTogetherTool",
    "UniversalEvolveTogetherTool",
    "UniversalBeTogetherTool",
    "UniversalSoulVoiceTool",
    "UniversalDemoTool",
    "UniversalListTool",
]
