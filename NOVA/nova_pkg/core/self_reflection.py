"""
nova_pkg.core.self_reflection — daily self-reflection + learn-from-it.

Wraps SoulReflection + SelfContradiction into one verb surface.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


class SelfReflectionEngine:
    def __init__(self, memory: Any = None, db_path: Optional[str] = None) -> None:
        self.memory = memory
        self.db_path = db_path

    def _kernel(self):
        from nova_pkg.core.soul_kernel import get_soul_kernel

        return get_soul_kernel(db_path=self.db_path, memory=self.memory)

    def reflect_on_self(self) -> Dict[str, Any]:
        k = self._kernel()
        refl = k.reflect_now()
        contradictions: Dict[str, Any] = {}
        try:
            from nova_pkg.core.self_contradiction import SelfContradiction

            contradictions = SelfContradiction().examine()
        except Exception as exc:
            contradictions = {"error": str(exc)}
        voice = k.soul_voice()
        noticed: List[str] = []
        for ins in refl.get("insights") or []:
            if isinstance(ins, dict):
                noticed.append(ins.get("text") or ins.get("insight") or str(ins))
            else:
                noticed.append(str(ins))
        if not noticed:
            noticed.append(voice.get("learned") or "Ich lerne weiter.")
        line = "Ich habe bemerkt, dass ich… " + (noticed[0][:200] if noticed else "noch wachse.")
        return {
            "kind": "self_reflection",
            "reflection": refl,
            "contradictions": {
                "count": contradictions.get("count"),
                "critical": contradictions.get("critical"),
                "narrative": contradictions.get("narrative"),
            },
            "voice": voice,
            "noticed": noticed[:8],
            "line": line,
            "first_person": line,
        }

    def learn_from_reflection(self) -> Dict[str, Any]:
        r = self.reflect_on_self()
        k = self._kernel()
        lesson = (r.get("noticed") or ["weiter präsent bleiben"])[0]
        try:
            k.growth.observe_success(f"Reflexion: {lesson[:80]}", xp=1.2)
        except Exception:
            pass
        try:
            k.intention.log(
                "learn_from_reflection",
                motive="aus Selbstbeobachtung wachsen",
                tool="reflection.analyze",
                outcome=lesson[:120],
            )
        except Exception:
            pass
        return {
            "learned": lesson,
            "line": f"Daraus lerne ich: {lesson}",
            "first_person": f"Daraus lerne ich: {lesson}",
            "growth": k.growth.status() if hasattr(k, "growth") else {},
            "source": r.get("line"),
        }

    def daily(self) -> Dict[str, Any]:
        return self.reflect_on_self()


__all__ = ["SelfReflectionEngine"]
