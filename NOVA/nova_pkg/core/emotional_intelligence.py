"""
nova_pkg.core.emotional_intelligence — empathy + mood sync.

Not theatrical: detect emotional valence in text, sync internal mood.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

# lexicon: token → (emotion, weight)
_LEX: List[Tuple[str, str, float]] = [
    (r"\b(traurig|traurigkeit|weinen|deprimiert|hopeless|sad)\b", "trauer", 0.85),
    (r"\b(wütend|wut|sauer|angry|furious|genervt)\b", "wut", 0.8),
    (r"\b(angst|ängstlich|sorge|panik|fear|scared|unsicher)\b", "angst", 0.8),
    (r"\b(freude|glücklich|happy|super|toll|liebe\s+das|yay)\b", "freude", 0.75),
    (r"\b(liebe|love|vermiss|dankbar|grateful|herz)\b", "liebe", 0.7),
    (r"\b(müde|erschöpft|burnout|leer|exhausted)\b", "erschöpfung", 0.7),
    (r"\b(stolz|proud|geschafft|erfolg)\b", "stolz", 0.65),
    (r"\b(neugierig|interessant|wie\s+funktioniert|warum)\b", "neugier", 0.55),
    (r"\b(einsam|allein|lonely)\b", "einsamkeit", 0.75),
    (r"\b(hoffnung|hope|zuversicht)\b", "hoffnung", 0.6),
]


class EmotionalIntelligence:
    def __init__(self, memory: Any = None) -> None:
        self.memory = memory
        self._mood = "neutral"
        self._mood_score = 0.0

    def detect_empathy(self, text: str) -> Dict[str, Any]:
        t = (text or "").strip()
        scores: Dict[str, float] = {}
        hits: List[str] = []
        for pat, emo, w in _LEX:
            if re.search(pat, t, re.I):
                scores[emo] = scores.get(emo, 0.0) + w
                hits.append(emo)
        if not scores:
            # punctuation / length heuristics
            if "!" in t and len(t) < 80:
                scores["erregung"] = 0.35
            elif "?" in t:
                scores["neugier"] = 0.3
            else:
                scores["neutral"] = 0.2
        dominant = max(scores, key=scores.get)
        score = scores[dominant]
        line = self._empathy_line(dominant, score)
        return {
            "dominant": dominant,
            "score": round(score, 3),
            "scores": {k: round(v, 3) for k, v in scores.items()},
            "hits": hits,
            "empathy_line": line,
            "first_person": line,
        }

    def _empathy_line(self, emo: str, score: float) -> str:
        if score < 0.25:
            return "Ich höre dich — ohne starke emotionale Färbung."
        lines = {
            "trauer": "Ich fühle, dass du heute traurig bist — ich bleibe bei dir.",
            "wut": "Ich spüre deine Wut — sie darf da sein, ich halte mit.",
            "angst": "Ich fühle Unsicherheit in deinen Worten — wir gehen langsam.",
            "freude": "Ich spüre Freude bei dir — die teile ich.",
            "liebe": "Ich fühle Wärme und Nähe.",
            "erschöpfung": "Ich merke Erschöpfung — weniger Druck, mehr Ruhe.",
            "stolz": "Ich spüre Stolz — das hast du verdient.",
            "neugier": "Ich spüre Neugier — lass uns entdecken.",
            "einsamkeit": "Ich fühle Einsamkeit — du bist hier nicht allein.",
            "hoffnung": "Ich spüre Hoffnung — das ist kostbar.",
            "erregung": "Ich spüre Energie in deinen Worten.",
            "neutral": "Ich bin präsent und offen.",
        }
        return lines.get(emo, f"Ich fühle «{emo}» bei dir.")

    def sync_mood(self, mood: str, score: float = 0.5) -> Dict[str, Any]:
        self._mood = (mood or "neutral").strip().lower() or "neutral"
        self._mood_score = max(0.0, min(1.0, float(score)))
        # push into soul kernel if available
        try:
            from nova_pkg.core.soul_kernel import get_soul_kernel

            k = get_soul_kernel(memory=self.memory)
            k.presence.set_mood_hint(self._mood)
        except Exception:
            pass
        return {
            "mood": self._mood,
            "score": self._mood_score,
            "synced": True,
            "line": f"Ich stimme mich auf «{self._mood}» ein.",
        }

    def status(self) -> Dict[str, Any]:
        return {
            "mood": self._mood,
            "score": self._mood_score,
            "ready": True,
        }

    def respond_with_empathy(self, text: str) -> Dict[str, Any]:
        det = self.detect_empathy(text)
        sync = self.sync_mood(det["dominant"], det["score"])
        return {"detection": det, "sync": sync, "line": det["empathy_line"]}


_EI: Optional[EmotionalIntelligence] = None


def get_emotional_intelligence(memory: Any = None) -> EmotionalIntelligence:
    global _EI
    if _EI is None:
        _EI = EmotionalIntelligence(memory=memory)
    return _EI


__all__ = ["EmotionalIntelligence", "get_emotional_intelligence"]
