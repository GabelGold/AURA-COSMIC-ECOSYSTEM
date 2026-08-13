"""
nova_pkg.core.sonic_soul — hear sound, not only text.

Microphones produce electrical impulses (PCM samples). Most stacks throw that
away after STT. This module keeps the raw signal path:

  impulse → features (freq/amp/rhythm/pauses) → emotion → speaker fingerprint
           → meaning hypothesis (prosody + optional transcript)

stdlib only: wave, struct, math, audioop (where available), array.
No forced STT — transcript is optional enrichment.
"""
from __future__ import annotations

import hashlib
import math
import struct
import wave
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union


SampleList = List[float]  # normalized -1..1


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def pcm_bytes_to_mono(
    data: bytes,
    *,
    sample_width: int = 2,
    channels: int = 1,
) -> SampleList:
    """Convert raw PCM little-endian to mono float samples in [-1, 1]."""
    if not data:
        return []
    if sample_width == 1:
        # unsigned 8-bit
        samples = [(b - 128) / 128.0 for b in data]
    elif sample_width == 2:
        n = len(data) // 2
        fmt = "<" + "h" * n
        try:
            ints = struct.unpack(fmt, data[: n * 2])
        except struct.error:
            ints = struct.unpack("<" + "h" * (len(data) // 2), data[: (len(data) // 2) * 2])
        samples = [i / 32768.0 for i in ints]
    elif sample_width == 4:
        n = len(data) // 4
        ints = struct.unpack("<" + "i" * n, data[: n * 4])
        samples = [i / 2147483648.0 for i in ints]
    else:
        raise ValueError("unsupported sample_width " + str(sample_width))

    if channels <= 1:
        return list(samples)
    # downmix
    mono: SampleList = []
    for i in range(0, len(samples) - channels + 1, channels):
        mono.append(sum(samples[i : i + channels]) / float(channels))
    return mono


def load_wav(path: Union[str, Path]) -> Tuple[SampleList, int]:
    """Load WAV file → (mono samples, sample_rate)."""
    path = Path(path)
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    return pcm_bytes_to_mono(frames, sample_width=sw, channels=ch), int(rate)


def synthesize_tone(
    freq_hz: float,
    duration_s: float = 0.5,
    rate: int = 16000,
    amplitude: float = 0.4,
    noise: float = 0.0,
) -> Tuple[SampleList, int]:
    """Generate synthetic tone (+ optional noise) for tests without a mic."""
    n = max(1, int(rate * duration_s))
    out: SampleList = []
    for i in range(n):
        t = i / float(rate)
        v = amplitude * math.sin(2 * math.pi * freq_hz * t)
        if noise:
            # deterministic pseudo-noise
            v += noise * (0.5 - ((i * 1103515245 + 12345) & 0x7FFF) / 32768.0)
        out.append(max(-1.0, min(1.0, v)))
    return out, rate


def write_wav(path: Union[str, Path], samples: SampleList, rate: int = 16000) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        buf = bytearray()
        for s in samples:
            i = int(max(-1.0, min(1.0, s)) * 32767)
            buf += struct.pack("<h", i)
        wf.writeframes(bytes(buf))
    return str(path)


@dataclass
class SonicPattern:
    sample_rate: int
    duration_s: float
    amplitude_rms: float
    amplitude_peak: float
    zero_crossing_rate: float
    spectral_centroid_hz: float
    dominant_band: str  # low | mid | high
    rhythm_bpm_est: float
    pause_ratio: float
    pause_count: int
    energy_contour: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sample_rate": self.sample_rate,
            "duration_s": round(self.duration_s, 3),
            "amplitude_rms": round(self.amplitude_rms, 4),
            "amplitude_peak": round(self.amplitude_peak, 4),
            "zero_crossing_rate": round(self.zero_crossing_rate, 4),
            "spectral_centroid_hz": round(self.spectral_centroid_hz, 1),
            "dominant_band": self.dominant_band,
            "rhythm_bpm_est": round(self.rhythm_bpm_est, 1),
            "pause_ratio": round(self.pause_ratio, 3),
            "pause_count": self.pause_count,
            "energy_contour": [round(x, 4) for x in self.energy_contour[:32]],
        }


def _rms(samples: Sequence[float]) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def _zcr(samples: Sequence[float]) -> float:
    if len(samples) < 2:
        return 0.0
    crosses = 0
    for i in range(1, len(samples)):
        if (samples[i - 1] >= 0) != (samples[i] >= 0):
            crosses += 1
    return crosses / float(len(samples) - 1)


def _frame_energies(samples: SampleList, rate: int, frame_ms: int = 30) -> List[float]:
    frame = max(1, int(rate * frame_ms / 1000.0))
    hop = frame
    energies: List[float] = []
    for i in range(0, len(samples) - frame + 1, hop):
        chunk = samples[i : i + frame]
        energies.append(_rms(chunk))
    return energies or [0.0]


def _spectral_centroid(samples: SampleList, rate: int) -> float:
    """
    Lightweight DFT magnitude centroid on a downsampled window (stdlib).
    Uses up to 2048 samples from the middle for speed.
    """
    if not samples:
        return 0.0
    n_max = 2048
    if len(samples) > n_max:
        start = (len(samples) - n_max) // 2
        window = samples[start : start + n_max]
    else:
        window = samples
    n = len(window)
    # Hann window
    w = [0.5 - 0.5 * math.cos(2 * math.pi * i / max(1, n - 1)) for i in range(n)]
    x = [window[i] * w[i] for i in range(n)]
    # real DFT magnitudes (only half spectrum)
    half = n // 2
    # skip DC-heavy tiny signals
    mags: List[float] = []
    freqs: List[float] = []
    # Coarser bins for speed: step
    step = max(1, half // 256)
    for k in range(1, half, step):
        re = 0.0
        im = 0.0
        for i in range(n):
            ang = 2 * math.pi * k * i / n
            re += x[i] * math.cos(ang)
            im -= x[i] * math.sin(ang)
        mag = math.hypot(re, im)
        mags.append(mag)
        freqs.append(k * rate / float(n))
    total = sum(mags) or 1e-12
    centroid = sum(freqs[i] * mags[i] for i in range(len(mags))) / total
    return float(centroid)


def _pause_stats(energies: List[float], thresh_ratio: float = 0.15) -> Tuple[float, int]:
    if not energies:
        return 0.0, 0
    peak = max(energies) or 1e-12
    thr = peak * thresh_ratio
    silent = [e < thr for e in energies]
    pause_ratio = sum(1 for s in silent if s) / float(len(silent))
    # count runs
    count = 0
    in_pause = False
    for s in silent:
        if s and not in_pause:
            count += 1
            in_pause = True
        elif not s:
            in_pause = False
    return pause_ratio, count


def _rhythm_bpm(energies: List[float], frame_ms: int = 30) -> float:
    """Estimate tempo from energy envelope autocorrelation peak."""
    if len(energies) < 8:
        return 0.0
    # normalize
    mean = sum(energies) / len(energies)
    x = [e - mean for e in energies]
    best_lag = 0
    best_corr = 0.0
    min_lag = max(2, int(200 / frame_ms))   # ~200ms
    max_lag = min(len(x) // 2, int(1500 / frame_ms))  # ~1.5s
    for lag in range(min_lag, max_lag + 1):
        corr = sum(x[i] * x[i + lag] for i in range(len(x) - lag))
        if corr > best_corr:
            best_corr = corr
            best_lag = lag
    if best_lag <= 0:
        return 0.0
    period_s = best_lag * frame_ms / 1000.0
    if period_s <= 0:
        return 0.0
    bpm = 60.0 / period_s
    # clamp to speech/music plausible
    return float(_clamp(bpm, 40.0, 200.0) if 40 <= bpm <= 200 else 0.0)


def analyze_sound(samples: SampleList, rate: int = 16000) -> SonicPattern:
    """Core ear: electrical impulse stream → acoustic features."""
    rate = max(1, int(rate))
    dur = len(samples) / float(rate)
    rms = _rms(samples)
    peak = max((abs(s) for s in samples), default=0.0)
    zcr = _zcr(samples)
    centroid = _spectral_centroid(samples, rate)
    energies = _frame_energies(samples, rate)
    pause_ratio, pause_count = _pause_stats(energies)
    bpm = _rhythm_bpm(energies)
    if centroid < 400:
        band = "low"
    elif centroid < 2000:
        band = "mid"
    else:
        band = "high"
    return SonicPattern(
        sample_rate=rate,
        duration_s=dur,
        amplitude_rms=rms,
        amplitude_peak=peak,
        zero_crossing_rate=zcr,
        spectral_centroid_hz=centroid,
        dominant_band=band,
        rhythm_bpm_est=bpm,
        pause_ratio=pause_ratio,
        pause_count=pause_count,
        energy_contour=energies[:: max(1, len(energies) // 16)][:32],
    )


class EmotionFromSound:
    """
    Prosody → emotion heuristic (not a deep model).
    Maps energy, pitch proxy (centroid), pauses, ZCR to emotion scores.
    """

    def detect(self, pattern: SonicPattern) -> Dict[str, Any]:
        scores = {
            "freude": 0.0,
            "frust": 0.0,
            "neugier": 0.0,
            "vertrauen": 0.0,
            "sorge": 0.0,
            "stolz": 0.0,
            "ruhe": 0.0,
            "unsicherheit": 0.0,
        }
        e = pattern.amplitude_rms
        peak = pattern.amplitude_peak
        z = pattern.zero_crossing_rate
        c = pattern.spectral_centroid_hz
        p = pattern.pause_ratio
        # high energy + high centroid → freude / stolz
        if e > 0.08 and c > 800:
            scores["freude"] += 0.45
            scores["stolz"] += 0.2
        # very high energy + mid/high → frust
        if e > 0.15 or peak > 0.7:
            scores["frust"] += 0.35
        # many pauses + low energy → unsicherheit / sorge
        if p > 0.35 and e < 0.08:
            scores["unsicherheit"] += 0.4
            scores["sorge"] += 0.25
        # moderate energy, low pauses → vertrauen / ruhe
        if 0.03 < e < 0.12 and p < 0.25:
            scores["vertrauen"] += 0.35
            scores["ruhe"] += 0.25
        # rising ZCR + mid energy → neugier
        if z > 0.12 and e > 0.04:
            scores["neugier"] += 0.4
        # low everything → ruhe
        if e < 0.03:
            scores["ruhe"] += 0.5
        # normalize soft
        total = sum(scores.values()) or 1.0
        if total < 0.2:
            scores["ruhe"] = 0.4
            total = sum(scores.values())
        # don't force sum=1, keep 0..1 caps
        scores = {k: _clamp(v) for k, v in scores.items()}
        dom = max(scores.items(), key=lambda kv: kv[1])
        return {
            "scores": scores,
            "dominant": dom[0],
            "dominant_score": round(dom[1], 3),
            "method": "prosody_heuristic_v1",
        }


def speaker_fingerprint(samples: SampleList, rate: int = 16000) -> str:
    """
    Lightweight speaker signature from coarse spectral/energy stats.
    Not biometric-grade — stable enough to distinguish synthetic tones / crude speakers.
    """
    pat = analyze_sound(samples, rate)
    # bucket features
    feats = [
        f"c{int(pat.spectral_centroid_hz // 50)}",
        f"z{int(pat.zero_crossing_rate * 100)}",
        f"e{int(pat.amplitude_rms * 100)}",
        f"b{pat.dominant_band}",
        f"p{int(pat.pause_ratio * 20)}",
    ]
    # also short histogram of abs samples
    hist = [0] * 8
    for s in samples[:: max(1, len(samples) // 2000)]:
        idx = min(7, int(abs(s) * 8))
        hist[idx] += 1
    feats.append("h" + "-".join(str(x) for x in hist))
    raw = "|".join(feats).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def identify_speaker(
    samples: SampleList,
    rate: int,
    gallery: Dict[str, str],
) -> Dict[str, Any]:
    """
    gallery: name → fingerprint.
    Returns best match or unknown.
    """
    fp = speaker_fingerprint(samples, rate)
    if not gallery:
        return {"speaker": "unknown", "fingerprint": fp, "confidence": 0.0, "method": "empty_gallery"}
    # exact match first
    for name, gfp in gallery.items():
        if gfp == fp:
            return {"speaker": name, "fingerprint": fp, "confidence": 0.95, "method": "exact"}
    # hamming on hex
    def ham(a: str, b: str) -> int:
        return sum(1 for i in range(min(len(a), len(b))) if a[i] != b[i]) + abs(len(a) - len(b))

    best_name = "unknown"
    best_d = 999
    for name, gfp in gallery.items():
        d = ham(fp, gfp)
        if d < best_d:
            best_d = d
            best_name = name
    conf = _clamp(1.0 - best_d / 16.0)
    if conf < 0.45:
        best_name = "unknown"
    return {
        "speaker": best_name,
        "fingerprint": fp,
        "confidence": round(conf, 3),
        "distance": best_d,
        "method": "fingerprint_hamming",
    }


@dataclass
class SonicUnderstanding:
    pattern: SonicPattern
    emotion: Dict[str, Any]
    speaker: Dict[str, Any]
    context: Dict[str, Any]
    meaning: Dict[str, Any]
    transcript: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern": self.pattern.to_dict(),
            "emotion": self.emotion,
            "speaker": self.speaker,
            "context": self.context,
            "meaning": self.meaning,
            "transcript": self.transcript,
            "heard_line": self.heard_line(),
        }

    def heard_line(self) -> str:
        sp = self.speaker.get("speaker") or "jemand"
        mood = self.emotion.get("dominant") or "unbekannt"
        ctx = self.context.get("situation") or "Gespräch"
        if self.transcript:
            return (
                f"Ich höre {sp} ({mood}) in {ctx}: „{self.transcript[:120]}“ "
                f"— Klang: {self.pattern.dominant_band}-Band, "
                f"Energie {self.pattern.amplitude_rms:.2f}."
            )
        return (
            f"Ich höre {sp}. Stimmung aus dem Klang: {mood}. "
            f"Situation: {ctx}. "
            f"(Band={self.pattern.dominant_band}, Pausen={self.pattern.pause_ratio:.0%}, "
            f"ohne STT — nur Schall.)"
        )


class SonicSoul:
    """
    The ear of the machine.
    Stores raw impulse metadata + understandings in memory lists (optional DB later).
    """

    def __init__(self) -> None:
        self.raw_log: List[Dict[str, Any]] = []
        self.sonic_memory: List[Dict[str, Any]] = []
        self.speaker_gallery: Dict[str, str] = {}
        self.emotion_detector = EmotionFromSound()

    def enroll_speaker(self, name: str, samples: SampleList, rate: int = 16000) -> str:
        fp = speaker_fingerprint(samples, rate)
        self.speaker_gallery[name] = fp
        return fp

    def hear(
        self,
        audio_impulse: Union[SampleList, bytes, str, Path],
        *,
        sample_rate: int = 16000,
        sample_width: int = 2,
        channels: int = 1,
        transcript: Optional[str] = None,
    ) -> SonicUnderstanding:
        """
        audio_impulse: float samples, raw PCM bytes, or path to .wav
        """
        if isinstance(audio_impulse, (str, Path)):
            samples, sample_rate = load_wav(audio_impulse)
        elif isinstance(audio_impulse, (bytes, bytearray)):
            samples = pcm_bytes_to_mono(
                bytes(audio_impulse), sample_width=sample_width, channels=channels
            )
        else:
            samples = list(audio_impulse)

        pattern = analyze_sound(samples, sample_rate)
        emotion = self.emotion_detector.detect(pattern)
        speaker = identify_speaker(samples, sample_rate, self.speaker_gallery)
        context = self._context(pattern, emotion, speaker, transcript)
        meaning = self._meaning(pattern, emotion, context, transcript)

        understanding = SonicUnderstanding(
            pattern=pattern,
            emotion=emotion,
            speaker=speaker,
            context=context,
            meaning=meaning,
            transcript=transcript,
        )
        # store raw meta (not full PCM forever — keep digest)
        digest = hashlib.sha256(
            struct.pack("<I", len(samples))
            + struct.pack("<f", pattern.amplitude_rms)
            + struct.pack("<f", pattern.spectral_centroid_hz)
        ).hexdigest()[:16]
        self.raw_log.append(
            {
                "digest": digest,
                "n_samples": len(samples),
                "rate": sample_rate,
                "pattern": pattern.to_dict(),
            }
        )
        self.sonic_memory.append(understanding.to_dict())
        if len(self.sonic_memory) > 200:
            self.sonic_memory = self.sonic_memory[-200:]
        if len(self.raw_log) > 200:
            self.raw_log = self.raw_log[-200:]
        return understanding

    def _context(
        self,
        pattern: SonicPattern,
        emotion: Dict[str, Any],
        speaker: Dict[str, Any],
        transcript: Optional[str],
    ) -> Dict[str, Any]:
        situation = "Gespräch"
        if pattern.pause_ratio > 0.4:
            situation = "zögerliches Sprechen / Nachdenken"
        if pattern.amplitude_rms > 0.18:
            situation = "betonte / laute Äußerung"
        if pattern.duration_s < 0.4:
            situation = "kurzer Impuls / Einwurf"
        if pattern.rhythm_bpm_est > 100 and pattern.amplitude_rms > 0.1:
            situation = "schneller, energischer Redeanteil"
        return {
            "situation": situation,
            "who": speaker.get("speaker") or "unknown",
            "mood": emotion.get("dominant"),
            "has_transcript": bool(transcript),
        }

    def _meaning(
        self,
        pattern: SonicPattern,
        emotion: Dict[str, Any],
        context: Dict[str, Any],
        transcript: Optional[str],
    ) -> Dict[str, Any]:
        # Prosody-first meaning; text only if provided
        intent = "mitteilen"
        mood = emotion.get("dominant")
        if mood == "unsicherheit" or pattern.pause_ratio > 0.4:
            intent = "Zweifel ausdrücken / Hilfe suchen"
        elif mood == "frust":
            intent = "Unmut / Druck signalisieren"
        elif mood == "freude":
            intent = "Freude / Zustimmung teilen"
        elif mood == "neugier":
            intent = "Interesse / Frage (prosodisch)"
        return {
            "intent_hypothesis": intent,
            "from_prosody": True,
            "from_text": bool(transcript),
            "text": transcript,
            "confidence": 0.55 if not transcript else 0.75,
            "summary": (
                f"{context.get('who')} wirkt {mood} "
                f"({context.get('situation')}) — Absichtshypothese: {intent}."
            ),
        }

    def status(self) -> Dict[str, Any]:
        return {
            "raw_log": len(self.raw_log),
            "sonic_memory": len(self.sonic_memory),
            "speakers_enrolled": list(self.speaker_gallery.keys()),
            "last": self.sonic_memory[-1] if self.sonic_memory else None,
        }


__all__ = [
    "pcm_bytes_to_mono",
    "load_wav",
    "synthesize_tone",
    "write_wav",
    "SonicPattern",
    "analyze_sound",
    "EmotionFromSound",
    "speaker_fingerprint",
    "identify_speaker",
    "SonicUnderstanding",
    "SonicSoul",
]
