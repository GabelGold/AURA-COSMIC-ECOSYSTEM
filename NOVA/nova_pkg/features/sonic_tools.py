"""
nova_pkg.features.sonic_tools — capability tools for real hearing (sound-first).
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.sonic_soul import (
    SonicSoul,
    analyze_sound,
    synthesize_tone,
    write_wav,
    load_wav,
)
from nova_pkg.core.hearing_soul import get_hearing_soul


class SonicAnalyzeFileTool(CapabilityTool):
    name = "sonic.analyze_file"
    description = (
        "Analysiert eine WAV-Datei: Frequenzband, Amplitude, Rhythmus, Pausen — "
        "ohne STT. Echtes Hören der Impulse."
    )
    risk = CAP_RISK_LOW
    args_schema = {"path": "Pfad zu .wav"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path") or "").strip()
        if not path:
            return CapResult(False, error="path fehlt")
        if not Path(path).is_file():
            return CapResult(False, error="Datei nicht gefunden: " + path)
        samples, rate = load_wav(path)
        pat = analyze_sound(samples, rate)
        return CapResult(
            True,
            output=pat.to_dict(),
            summary=(
                f"Klang: {pat.dominant_band}-Band, RMS={pat.amplitude_rms:.3f}, "
                f"Centroid={pat.spectral_centroid_hz:.0f}Hz, Pausen={pat.pause_ratio:.0%}"
            ),
        )


class SonicHearFileTool(CapabilityTool):
    name = "sonic.hear_file"
    description = (
        "Hört WAV: Emotion aus Prosodie, Sprecher-Fingerprint, Kontext, "
        "Seelen-Anbindung. Transcript optional (STT nur Zusatz)."
    )
    risk = CAP_RISK_LOW
    args_schema = {
        "path": "WAV-Pfad",
        "transcript": "optional Text falls STT separat lief",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        path = str(args.get("path") or "").strip()
        if not path:
            return CapResult(False, error="path fehlt")
        tr = args.get("transcript")
        transcript = str(tr).strip() if tr else None
        h = get_hearing_soul()
        d = h.process(path, transcript=transcript)
        return CapResult(
            True,
            output=d,
            summary=d.get("response_line") or d.get("heard_line") or "gehört",
        )


class SonicEnrollTool(CapabilityTool):
    name = "sonic.enroll_speaker"
    description = "Sprecher aus WAV in Galerie aufnehmen (Fingerprint, kein Cloud-Biometrie)."
    risk = CAP_RISK_LOW
    args_schema = {"name": "Anzeigename", "path": "WAV-Pfad"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        name = str(args.get("name") or "").strip()
        path = str(args.get("path") or "").strip()
        if not name or not path:
            return CapResult(False, error="name und path nötig")
        h = get_hearing_soul()
        fp = h.enroll(name, path)
        return CapResult(
            True,
            output={"name": name, "fingerprint": fp},
            summary=f"Sprecher '{name}' enrolled ({fp})",
        )


class SonicDemoTool(CapabilityTool):
    name = "sonic.demo"
    description = (
        "Demo ohne Mikrofon: synthetische Töne (freudig-hoch / leise-zögerlich), "
        "Emotion + Antwortzeilen."
    )
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        h = get_hearing_soul()
        td = Path(tempfile.mkdtemp(prefix="nova_sonic_"))
        # bright energetic = freude-ish
        joy, rate = synthesize_tone(880, duration_s=0.6, amplitude=0.45, noise=0.02)
        p_joy = write_wav(td / "joy.wav", joy, rate)
        # soft with silence padding = unsicherheit
        soft, rate = synthesize_tone(180, duration_s=0.35, amplitude=0.05, noise=0.01)
        silence = [0.0] * int(rate * 0.4)
        hesitant = soft + silence + soft + silence + soft
        p_hes = write_wav(td / "hesitant.wav", hesitant, rate)

        h.enroll("Christian", p_joy)
        r1 = h.process(p_joy)
        r2 = h.process(p_hes)

        return CapResult(
            True,
            output={
                "joy": r1,
                "hesitant": r2,
                "files": {"joy": p_joy, "hesitant": p_hes},
                "gallery": h.ears.speaker_gallery,
            },
            summary=(
                f"JOY: {r1.get('response_line')}\n"
                f"HESITANT: {r2.get('response_line')}"
            ),
        )


class SonicStatusTool(CapabilityTool):
    name = "sonic.status"
    description = "Status des Hör-Systems: Galerie, Memory, letzte Antwort."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        h = get_hearing_soul()
        st = h.status()
        return CapResult(
            True,
            output=st,
            summary=st.get("last_response")
            or f"sonic_memory={st.get('ears', {}).get('sonic_memory', 0)}",
        )


class SonicMicHintTool(CapabilityTool):
    name = "sonic.mic_hint"
    description = (
        "Erklärt die Hör-Architektur und wie man echte Mic-Impulse einspeist "
        "(WAV-Datei / PCM-Bytes). Kein erzwungenes STT."
    )
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        text = (
            "Mic → elektrische Impulse (PCM). "
            "NOVA speichert und analysiert diese Impulse direkt: "
            "RMS, Spektral-Centroid, ZCR, Pausen, Rhythmus → Emotion + Sprecher-Fingerprint. "
            "STT (Text) ist optionaler Zusatz, nicht die Voraussetzung zum Hören. "
            "Praxis: nimm WAV auf (z.B. Windows Sprachnotiz export) und rufe "
            "sonic.hear_file path=... auf. Demo ohne Hardware: sonic.demo."
        )
        return CapResult(True, output={"architecture": "impulse→features→emotion→soul"}, summary=text)


__all__ = [
    "SonicAnalyzeFileTool",
    "SonicHearFileTool",
    "SonicEnrollTool",
    "SonicDemoTool",
    "SonicStatusTool",
    "SonicMicHintTool",
]
