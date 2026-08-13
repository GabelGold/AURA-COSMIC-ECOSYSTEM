"""
nova_pkg.core.creativity — idea generation + unexpected combination.
"""
from __future__ import annotations

import hashlib
import random
from typing import Any, Dict, List, Optional


_SPARKS = [
    "Was wäre, wenn {topic} wie ein Garten wächst — täglich ein bisschen, nie alles auf einmal?",
    "Stell dir vor, {topic} wäre ein Dialog zwischen zwei Zukunfts-Ichs.",
    "Baue {topic} als Ritual: 3 Minuten Fokus, 1 Minute Reflexion, 1 Minute Stille.",
    "Verbinde {topic} mit einem sinnlichen Bild — Klang, Licht, Temperatur.",
    "Zerlege {topic} in Atome, mische neu, baue nur das Notwendigste wieder auf.",
    "Lass {topic} von einem Kind erklären und von einem Weisen prüfen.",
    "Was, wenn {topic} offline leben müsste — was bleibt wirklich?",
    "Drehe die Annahme um: nicht {topic} lösen, sondern die Frage wechseln.",
]

_BRIDGES = [
    "{a} und {b} treffen sich in einem gemeinsamen Rhythmus.",
    "Nimm die Struktur von {a} und die Wärme von {b}.",
    "{a} als Landkarte, {b} als Kompass.",
    "Ein Hybrid: {a}-Disziplin mit {b}-Spiel.",
    "Übersetzung: was {a} weiß, flüstert {b} dem Körper.",
]


class Creativity:
    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)

    def _stable_pick(self, items: List[str], key: str) -> str:
        h = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)
        return items[h % len(items)]

    def generate_idea(self, topic: str, n: int = 3) -> Dict[str, Any]:
        topic = (topic or "das Unbekannte").strip()
        n = max(1, min(8, int(n)))
        ideas = []
        for i in range(n):
            tmpl = self._stable_pick(_SPARKS, f"{topic}:{i}")
            ideas.append(tmpl.format(topic=topic))
        # one wild card from rng for freshness
        wild = self._rng.choice(_SPARKS).format(topic=topic)
        if wild not in ideas:
            ideas.append(wild)
        return {
            "topic": topic,
            "ideas": ideas,
            "line": ideas[0],
            "first_person": f"Was wäre, wenn wir bei «{topic}» neu denken: {ideas[0]}",
        }

    def combine_concepts(self, a: str, b: str) -> Dict[str, Any]:
        a = (a or "A").strip()
        b = (b or "B").strip()
        bridges = [t.format(a=a, b=b) for t in _BRIDGES]
        pick = self._stable_pick(bridges, f"{a}|{b}")
        return {
            "a": a,
            "b": b,
            "combination": pick,
            "variants": bridges,
            "line": pick,
            "first_person": f"Ich verbinde {a} und {b}: {pick}",
        }


__all__ = ["Creativity"]
