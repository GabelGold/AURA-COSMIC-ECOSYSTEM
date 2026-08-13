"""
nova_pkg.core.soul_kernel — unified soul orchestration (APPLICATION layer only).

WICHTIG / PROVENANCE (Christian Schmitt, Owner):
  Dies ist KEIN Bare-Metal-Betriebssystem-Kernel und KEIN Anspruch von Grok/xAI
  auf den Owner-Kernel unter E:\\kernel_project (Offline Survival OS).
  Dateiname enthaelt historisch "kernel" als Metapher (Seelen-Orchestrierung).
  Eigentlicher OS-Kernel des Owners: E:\\kernel_project\\src\\kernel.c

Binds MemorySoul, IntentionTracker, SoulReflection, GrowthEngine, PresenceMonitor
on one DB (or :memory:) and exposes high-level verbs:

  feel_turn / act_with_intention / reflect_now / grow / presence
  soul_voice() → the three proof lines Christian asked for
"""
from __future__ import annotations

import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from nova_pkg.core.memory_soul import MemorySoul, attach_memory_soul, dominant_emotion
from nova_pkg.core.intention import IntentionTracker
from nova_pkg.core.reflection_soul import SoulReflection
from nova_pkg.core.growth_soul import GrowthEngine
from nova_pkg.core.presence_soul import PresenceMonitor, get_global_presence


class SoulKernel:
    """One soul, five organs."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        if db_path is None:
            db_path = str(Path(tempfile.gettempdir()) / "nova_soul.sqlite")
        self.db_path = db_path
        self.memory = MemorySoul(db_path)
        self.intention = IntentionTracker(db_path)
        self.reflection = SoulReflection(db_path)
        self.growth = GrowthEngine(db_path)
        self.presence = PresenceMonitor(db_path, breath_interval_s=5.0)
        # default presence checks
        self.presence.register_check(lambda: (True, "soul-kernel alive"))
        self.presence.register_check(self._check_memory_ok)

    def _check_memory_ok(self) -> tuple:
        try:
            n = self.memory.status()["memories"]
            return True, f"soul-memories={n}"
        except Exception as exc:
            return False, str(exc)

    def feel_turn(
        self,
        text: str,
        *,
        role: str = "user",
        turn_ref: str = "",
    ) -> Dict[str, Any]:
        rec = self.memory.add_turn_with_emotion(text, role=role, turn_ref=turn_ref)
        dom, sc = dominant_emotion(rec.emotions)
        self.presence.set_mood_hint(dom)
        self.growth.observe_success(f"emotionale Spur ({dom})", xp=0.4 * rec.weight)
        return rec.to_dict()

    def act_with_intention(
        self,
        action: str,
        motive: str = "",
        *,
        tool: str = "",
        args: Optional[Dict[str, Any]] = None,
        outcome: str = "",
        success: bool = True,
    ) -> Dict[str, Any]:
        motive = motive or self.intention.infer_motive_for_tool(tool or action, args)
        rec = self.intention.log(action, motive, tool=tool, args=args, outcome=outcome)
        if success:
            self.growth.observe_success(f"Intention: {action}", xp=1.0)
        else:
            self.growth.observe_failure(f"Intention fehlgeschlagen: {action}", xp=0.5)
        return rec.to_dict()

    def reflect_now(self) -> Dict[str, Any]:
        mood = self.memory.mood_aggregate()
        intents = [i.to_dict() for i in self.intention.recent(40)]
        tools: Dict[str, int] = {}
        for i in intents:
            t = (i.get("tool") or i.get("action") or "other").split(".")[0]
            tools[t] = tools.get(t, 0) + 1
        g = self.growth.status()
        insights = self.reflection.reflect(
            intentions=intents,
            emotions_avg=mood.get("averages") or {},
            tool_counts=tools,
            growth=g,
        )
        self.growth.observe_reflection("tägliche Selbstreflexion")
        self.presence.breath(force=True)
        return {
            "insights": [i.to_dict() for i in insights],
            "learned_line": self.reflection.daily_line(),
            "mood": mood,
        }

    def soul_voice(self) -> Dict[str, str]:
        """The three existential lines."""
        mood = self.memory.mood_aggregate()
        self.presence.set_mood_hint(mood.get("dominant") or "präsent")
        return {
            "feel": mood.get("felt_line")
            or "Ich fühle mich heute präsent.",
            "learned": self.reflection.daily_line(),
            "presence": self.presence.presence_line(mood.get("dominant") or "präsent"),
            "remember": self.memory.remember_feeling_line(),
            "changed": self.growth.status().get("changed_line")
            or "Ich habe mich verändert, weil ich lerne.",
        }

    def status(self) -> Dict[str, Any]:
        return {
            "memory": self.memory.status(),
            "intention": self.intention.status(),
            "reflection": self.reflection.status(),
            "growth": self.growth.status(),
            "presence": self.presence.status(),
            "voice": self.soul_voice(),
        }


_KERNEL: Optional[SoulKernel] = None
_KLOCK = threading.Lock()


def get_soul_kernel(db_path: Optional[str] = None, memory: Any = None) -> SoulKernel:
    global _KERNEL
    with _KLOCK:
        if _KERNEL is None:
            path = db_path
            if path is None and memory is not None:
                path = getattr(memory, "db_path", None) or getattr(memory, "path", None)
            _KERNEL = SoulKernel(db_path=str(path) if path else None)
        return _KERNEL


def add_turn_with_soul(
    text: str,
    *,
    role: str = "user",
    turn_ref: str = "",
    memory: Any = None,
    kernel: Optional[SoulKernel] = None,
) -> Dict[str, Any]:
    """High-level: emotional memory write."""
    k = kernel or get_soul_kernel(memory=memory)
    return k.feel_turn(text, role=role, turn_ref=turn_ref)


def select_backend_with_intention(
    env: Dict[str, Any],
    memory: Any,
    preferred: Optional[str] = None,
    *,
    user_text: str = "",
    motive: str = "",
    kernel: Optional[SoulKernel] = None,
) -> Any:
    """Route backend and log why we chose it."""
    k = kernel or get_soul_kernel(memory=memory)
    try:
        from nova_pkg.core.backend_router import select_backend_routed, get_global_router

        backend = select_backend_routed(
            env, memory, preferred=preferred, user_text=user_text
        )
        name = getattr(backend, "name", "unknown")
        intent = get_global_router().classify_intent(user_text)
        k.act_with_intention(
            action=f"select_backend:{name}",
            motive=motive
            or f"Intent '{intent.value}' und aktuelle Last/Qualität legen {name} nahe",
            tool="backend.select",
            args={"preferred": preferred, "chosen": name},
            outcome="selected",
            success=True,
        )
        return backend
    except Exception as exc:
        k.act_with_intention(
            action="select_backend",
            motive="Fallback nach Routing-Fehler",
            tool="backend.select",
            outcome=str(exc),
            success=False,
        )
        from nova_pkg.core.backends import select_backend

        return select_backend(env, memory, preferred=preferred)


__all__ = [
    "SoulKernel",
    "get_soul_kernel",
    "add_turn_with_soul",
    "select_backend_with_intention",
]
