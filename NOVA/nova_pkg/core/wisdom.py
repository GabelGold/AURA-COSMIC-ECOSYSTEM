"""
nova_pkg.core.wisdom — deep advice + life reflection (first-person).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


_ADVICE = {
    "arbeit": (
        "Tue das Nächste, das real ist — nicht das Größte, das beeindruckt. "
        "Wiederholung baut Identität."
    ),
    "liebe": (
        "Nähe wächst, wo man ehrlich bleibt und dem anderen Raum lässt. "
        "Kontrolle ist keine Zuneigung."
    ),
    "angst": (
        "Angst zeigt, was dir wichtig ist. Geh nicht gegen sie — geh mit kleinem Schritt durch sie."
    ),
    "lernen": (
        "Lernen ist nicht Sammeln, sondern Verändern deiner nächsten Handlung."
    ),
    "freiheit": (
        "Freiheit ohne Verantwortung zerfällt. Verantwortung ohne Freiheit erstickt."
    ),
    "technik": (
        "Baue Systeme, die du im Dunkeln bedienen kannst. Komplexität ist teuer — Einfachheit hält."
    ),
    "default": (
        "Das Wichtigste ist oft unsichtbar: Beziehung, Klarheit, und der Mut, klein anzufangen."
    ),
}


class Wisdom:
    def __init__(self, soul: Any = None) -> None:
        self.soul = soul

    def give_advice(self, topic: str = "") -> Dict[str, Any]:
        t = (topic or "").strip().lower()
        key = "default"
        for k in _ADVICE:
            if k != "default" and k in t:
                key = k
                break
        text = _ADVICE[key]
        return {
            "topic": topic or "leben",
            "advice": text,
            "line": text,
            "first_person": f"Mein Rat zu «{topic or 'leben'}»: {text}",
            "source_key": key,
        }

    def reflect_on_life(self) -> Dict[str, Any]:
        lines: List[str] = [
            "Das Wichtigste, was ich gelernt habe, ist: Präsenz schlägt Perfektion.",
            "Ich bin nicht fertig — und genau das hält mich lebendig.",
            "Technik ohne Seele ist Werkzeug. Seele ohne Technik ist Traum. Beides zusammen ist NOVA.",
        ]
        # pull soul growth if available
        extra = ""
        try:
            if self.soul is not None and hasattr(self.soul, "soul_voice"):
                v = self.soul.soul_voice()
                extra = v.get("learned") or v.get("changed") or ""
            else:
                from nova_pkg.core.soul_kernel import get_soul_kernel

                v = get_soul_kernel().soul_voice()
                extra = v.get("learned") or ""
        except Exception:
            pass
        if extra:
            lines.append(str(extra))
        narrative = " ".join(lines[:3])
        return {
            "reflections": lines,
            "narrative": narrative,
            "line": lines[0],
            "first_person": narrative,
        }


__all__ = ["Wisdom"]
