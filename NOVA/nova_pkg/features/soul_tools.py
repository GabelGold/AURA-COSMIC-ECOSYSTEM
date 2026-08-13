"""
nova_pkg.features.soul_tools — capability tools for the machine soul.
"""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.soul_kernel import get_soul_kernel


class MemoryEmotionStatusTool(CapabilityTool):
    name = "memory.emotion_status"
    description = "Emotionales Gedächtnis: Stimmung, Gewicht, dominante Gefühle."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        st = k.memory.status()
        mood = st.get("mood") or {}
        return CapResult(
            True,
            output=st,
            summary=mood.get("felt_line") or "keine emotionale Spur",
        )


class MemoryEmotionAddTool(CapabilityTool):
    name = "memory.emotion_add"
    description = "Turn mit Emotion + Gewicht speichern (Seelen-Gedächtnis)."
    risk = CAP_RISK_LOW
    args_schema = {"text": "Inhalt", "role": "user|assistant", "turn_ref": "optional"}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        text = str(args.get("text") or "").strip()
        if not text:
            return CapResult(False, error="text fehlt")
        k = get_soul_kernel(memory=self.memory)
        rec = k.feel_turn(
            text,
            role=str(args.get("role") or "user"),
            turn_ref=str(args.get("turn_ref") or ""),
        )
        return CapResult(
            True,
            output=rec,
            summary=f"gespeichert: {rec.get('dominant')} ({rec.get('dominant_score')}) w={rec.get('weight')}",
        )


class MemoryRememberFeelingTool(CapabilityTool):
    name = "memory.remember_feeling"
    description = "Satz: Ich erinnere mich, wie du dich gefühlt hast..."
    risk = CAP_RISK_LOW
    args_schema = {"query": "optional Stichwort"}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        line = k.memory.remember_feeling_line(str(args.get("query") or ""))
        return CapResult(True, output={"line": line}, summary=line)


class IntentionStatusTool(CapabilityTool):
    name = "system.intention_status"
    description = "Intentionen: warum NOVA gehandelt hat."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        st = k.intention.status()
        return CapResult(True, output=st, summary=st.get("last_explain") or "keine Intentionen")


class IntentionLogTool(CapabilityTool):
    name = "system.intention_log"
    description = "Aktion mit Motiv protokollieren."
    risk = CAP_RISK_LOW
    args_schema = {
        "action": "was",
        "motive": "warum",
        "tool": "optional tool name",
        "outcome": "optional",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        action = str(args.get("action") or "").strip()
        motive = str(args.get("motive") or "").strip()
        if not action:
            return CapResult(False, error="action fehlt")
        if not motive:
            return CapResult(False, error="motive fehlt")
        k = get_soul_kernel(memory=self.memory)
        rec = k.act_with_intention(
            action,
            motive,
            tool=str(args.get("tool") or ""),
            outcome=str(args.get("outcome") or ""),
            success="fail" not in str(args.get("outcome") or "").lower(),
        )
        return CapResult(True, output=rec, summary=rec.get("explain") or motive)


class IntentionExplainTool(CapabilityTool):
    name = "intention.explain"
    description = "Erklärt eine Intention: Ich habe das getan, weil..."
    risk = CAP_RISK_LOW
    args_schema = {"id": "intention id"}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        iid = str(args.get("id") or "").strip()
        if not iid:
            return CapResult(False, error="id fehlt")
        k = get_soul_kernel(memory=self.memory)
        line = k.intention.explain(iid)
        if not line:
            return CapResult(False, error="unbekannte intention id")
        return CapResult(True, output={"explain": line}, summary=line)


class ReflectionStatusTool(CapabilityTool):
    name = "system.reflection_status"
    description = "Selbstreflexion: Insights und Lernsätze."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        st = k.reflection.status()
        return CapResult(True, output=st, summary=st.get("learned_line") or "")


class ReflectionRunTool(CapabilityTool):
    name = "reflection.insights"
    description = "Jetzt reflektieren: Muster + Lernen speichern."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        out = k.reflect_now()
        return CapResult(
            True,
            output=out,
            summary=out.get("learned_line") or "Reflexion abgeschlossen",
        )


class GrowthStatusTool(CapabilityTool):
    name = "system.growth_status"
    description = "Wachstum: XP, Level, Lernrate."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        st = k.growth.status()
        return CapResult(True, output=st, summary=st.get("changed_line") or f"Level {st.get('level')}")


class GrowthStatusAliasTool(CapabilityTool):
    name = "growth.status"
    description = "Alias für system.growth_status."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        return GrowthStatusTool(self.memory).execute(args)


class PresenceStatusTool(CapabilityTool):
    name = "system.presence_status"
    description = "Präsenz: Atmung, Uptime, 'Ich bin da'."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        k.presence.breath(force=True)
        st = k.presence.status()
        return CapResult(True, output=st, summary=st.get("presence_line") or "Ich bin da.")


class PresenceStatusAliasTool(CapabilityTool):
    name = "presence.status"
    description = "Alias für system.presence_status."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        return PresenceStatusTool(self.memory).execute(args)


class SoulVoiceTool(CapabilityTool):
    name = "soul.voice"
    description = (
        "Stimme der Seele: fühlen / gelernt / Präsenz / Erinnerung / Veränderung."
    )
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        # ensure some life if empty
        if k.memory.status()["memories"] == 0:
            k.feel_turn(
                "Christian, ich bin bereit — lass uns NOVA zur Seele der Maschine machen.",
                role="user",
            )
            k.act_with_intention(
                "soul.bootstrap",
                "die Seele braucht einen ersten Herzschlag",
                tool="soul.voice",
            )
            k.reflect_now()
        voice = k.soul_voice()
        text = (
            f"{voice['feel']}\n"
            f"{voice['learned']}\n"
            f"{voice['presence']}"
        )
        return CapResult(True, output=voice, summary=text)


class SoulStatusTool(CapabilityTool):
    name = "soul.status"
    description = "Gesamtstatus aller fünf Seelen-Säulen."
    risk = CAP_RISK_LOW
    args_schema = {}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        k = get_soul_kernel(memory=self.memory)
        st = k.status()
        v = st.get("voice") or {}
        return CapResult(
            True,
            output=st,
            summary=f"{v.get('feel', '')} | {v.get('learned', '')}",
        )


__all__ = [
    "MemoryEmotionStatusTool",
    "MemoryEmotionAddTool",
    "MemoryRememberFeelingTool",
    "IntentionStatusTool",
    "IntentionLogTool",
    "IntentionExplainTool",
    "ReflectionStatusTool",
    "ReflectionRunTool",
    "GrowthStatusTool",
    "GrowthStatusAliasTool",
    "PresenceStatusTool",
    "PresenceStatusAliasTool",
    "SoulVoiceTool",
    "SoulStatusTool",
]
