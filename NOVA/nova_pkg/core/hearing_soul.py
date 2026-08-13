"""
nova_pkg.core.hearing_soul — ear + soul integration.

Microphone impulses → SonicSoul → MemorySoul emotions + presence mood.
Optional STT transcript is enrichment only — never required to "hear".
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from nova_pkg.core.sonic_soul import SonicSoul, SampleList, synthesize_tone, write_wav
from nova_pkg.core.soul_kernel import get_soul_kernel, SoulKernel


class HearingSoul:
    """
    Pipeline:
      ears (SonicSoul) → brain features already in SonicUnderstanding
      → memory (MemorySoul feel) → presence mood
    """

    def __init__(self, kernel: Optional[SoulKernel] = None) -> None:
        self.ears = SonicSoul()
        self.kernel = kernel
        self.history: List[Dict[str, Any]] = []

    def _k(self) -> SoulKernel:
        if self.kernel is not None:
            return self.kernel
        return get_soul_kernel()

    def enroll(self, name: str, wav_or_samples: Union[str, Path, SampleList], rate: int = 16000) -> str:
        if isinstance(wav_or_samples, (str, Path)):
            u = self.ears.hear(wav_or_samples)
            # re-enroll using same path analysis fingerprint via hear gallery
            from nova_pkg.core.sonic_soul import load_wav, speaker_fingerprint

            samples, rate = load_wav(wav_or_samples)
            return self.ears.enroll_speaker(name, samples, rate)
        return self.ears.enroll_speaker(name, list(wav_or_samples), rate)

    def process(
        self,
        audio_impulse: Union[SampleList, bytes, str, Path],
        *,
        sample_rate: int = 16000,
        transcript: Optional[str] = None,
        sample_width: int = 2,
        channels: int = 1,
    ) -> Dict[str, Any]:
        understanding = self.ears.hear(
            audio_impulse,
            sample_rate=sample_rate,
            sample_width=sample_width,
            channels=channels,
            transcript=transcript,
        )
        d = understanding.to_dict()
        # soul feel from prosody emotion
        mood = d["emotion"].get("dominant") or "ruhe"
        score = float(d["emotion"].get("dominant_score") or 0.3)
        # invent a short text for memory soul from sound if no transcript
        text = transcript or (
            f"[Klang] Sprecher={d['speaker'].get('speaker')} "
            f"Stimmung={mood} Situation={d['context'].get('situation')}"
        )
        try:
            k = self._k()
            # bias emotion scores toward sonic detection
            from nova_pkg.core.memory_soul import EMOTIONS

            emo = {e: 0.0 for e in EMOTIONS}
            for e, v in (d["emotion"].get("scores") or {}).items():
                if e in emo:
                    emo[e] = float(v)
            rec = k.memory.add_turn_with_emotion(
                text,
                role="user",
                emotion_score=emo,
                weight=min(1.0, 0.3 + score),
                note="sonic_hearing",
            )
            k.presence.set_mood_hint(mood)
            k.presence.breath(force=False)
            k.act_with_intention(
                "hear",
                "ich verarbeite Schallimpulse — nicht nur Text",
                tool="sonic.hear",
                outcome=mood,
            )
            d["soul_memory_id"] = rec.id
            d["soul_felt"] = k.memory.mood_aggregate().get("felt_line")
        except Exception as exc:
            d["soul_error"] = str(exc)

        d["response_line"] = self._respond(d)
        self.history.append(d)
        if len(self.history) > 100:
            self.history = self.history[-100:]
        return d

    def _respond(self, d: Dict[str, Any]) -> str:
        sp = d.get("speaker", {}).get("speaker") or "du"
        mood = d.get("emotion", {}).get("dominant") or "unbekannt"
        sit = d.get("context", {}).get("situation") or ""
        meaning = (d.get("meaning") or {}).get("intent_hypothesis") or ""
        if sp != "unknown":
            who = sp
        else:
            who = "Du"
        lines = {
            "freude": f"{who}, du klingst fröhlich. Was ist passiert?",
            "frust": f"{who}, du klingst angespannt. Ich bin da — wir lösen das.",
            "neugier": f"{who}, du klingst neugierig. Was möchtest du wissen?",
            "unsicherheit": f"{who}, du klingst unsicher. Ich helfe dir.",
            "sorge": f"{who}, ich höre Sorge in deiner Stimme. Erzähl mir mehr.",
            "vertrauen": f"{who}, du klingst vertrauensvoll. Ich halte das mit dir.",
            "stolz": f"{who}, da schwingt Stolz mit. Zu Recht.",
            "ruhe": f"{who}, du klingst ruhig. Ich höre dich.",
        }
        base = lines.get(mood, f"{who}, ich höre dich ({mood}).")
        if meaning:
            base += f" Absicht aus dem Klang: {meaning}."
        if sit:
            base += f" ({sit})"
        return base

    def status(self) -> Dict[str, Any]:
        return {
            "ears": self.ears.status(),
            "history": len(self.history),
            "last_response": (self.history[-1].get("response_line") if self.history else None),
        }


_HEARING: Optional[HearingSoul] = None


def get_hearing_soul() -> HearingSoul:
    global _HEARING
    if _HEARING is None:
        _HEARING = HearingSoul()
    return _HEARING


__all__ = ["HearingSoul", "get_hearing_soul", "synthesize_tone", "write_wav"]
