"""
nova_pkg.core.intuition — fast associative leaps + self-check.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional


class Intuition:
    def __init__(self) -> None:
        self._last: Optional[Dict[str, Any]] = None

    def intuitive_guess(self, question: str, *, context: str = "") -> Dict[str, Any]:
        q = (question or "").strip()
        ctx = (context or "").strip()
        blob = f"{q}\n{ctx}".lower()
        # heuristic leaps — not ML, deliberate pattern
        guesses: List[str] = []
        if any(w in blob for w in ("fehler", "bug", "crash", "hängt", "error")):
            guesses.append("Die Ursache sitzt oft in Timing, State oder Doppel-Instanz — nicht im offensichtlichen Symptom.")
        if any(w in blob for w in ("langsam", "slow", "timeout", "boot")):
            guesses.append("Der Flaschenhals ist eher Startpfad/IO als die eigentliche Logik.")
        if any(w in blob for w in ("fühl", "liebe", "angst", "traurig")):
            guesses.append("Hier zählt Präsenz mehr als die perfekte Antwort.")
        if any(w in blob for w in ("zukunft", "plan", "nächste", "soll ich")):
            guesses.append("Der nächste sinnvolle Schritt ist der kleinste, der Realität testet.")
        if not guesses:
            # hash-stable generic leap
            h = int(hashlib.md5(q.encode("utf-8")).hexdigest()[:6], 16)
            pool = [
                "Die Antwort liegt in dem, was wir noch nicht gemessen haben.",
                "Weniger Optionen, klarerer Schnitt — dann wird es sichtbar.",
                "Dein Bauchgefühl zeigt auf den Teil, den der Kopf überspringt.",
                "Es fehlt ein Feedback-Loop, kein weiteres Feature.",
            ]
            guesses.append(pool[h % len(pool)])

        conf = 0.45 + 0.1 * min(3, len(re.findall(r"\w+", q)))
        conf = min(0.85, conf)
        out = {
            "question": q,
            "guess": guesses[0],
            "alternates": guesses[1:],
            "confidence": round(conf, 3),
            "line": f"Ich habe das Gefühl, dass… {guesses[0]}",
            "first_person": f"Ich habe das Gefühl, dass… {guesses[0]}",
        }
        self._last = out
        return out

    def check_intuition(
        self,
        guess: Optional[str] = None,
        *,
        evidence: str = "",
        outcome: Optional[bool] = None,
    ) -> Dict[str, Any]:
        g = guess or (self._last or {}).get("guess") or ""
        ev = (evidence or "").strip()
        score = 0.5
        notes = []
        if outcome is True:
            score = 0.9
            notes.append("bestätigt")
        elif outcome is False:
            score = 0.15
            notes.append("widerlegt")
        elif ev:
            # only use evidence scoring when no explicit outcome
            gt = set(re.findall(r"\w+", g.lower()))
            et = set(re.findall(r"\w+", ev.lower()))
            if gt and et:
                overlap = len(gt & et) / max(1, len(gt))
                score = 0.3 + 0.6 * overlap
                notes.append(f"evidence_overlap={overlap:.2f}")
        if outcome is True and ev:
            notes.append("evidence_noted")
        verdict = "plausibel" if score >= 0.55 else "unsicher" if score >= 0.35 else "schwach"
        return {
            "guess": g,
            "score": round(score, 3),
            "verdict": verdict,
            "notes": notes,
            "line": f"Intuition-Check: {verdict} ({score:.2f}).",
            "first_person": f"Ich prüfe mein Gefühl: {verdict}.",
        }


__all__ = ["Intuition"]
