"""
nova_pkg.features.mirror_tools — astonishment suite:

self.portrait · self.timelapse · self.future · self.contradictions · self.mirror_all
"""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.self_portrait import SelfPortrait
from nova_pkg.core.time_lapse import TimeLapse
from nova_pkg.core.future_vision import FutureVision
from nova_pkg.core.self_contradiction import SelfContradiction
from nova_pkg.core.soul_kernel import get_soul_kernel


class SelfPortraitTool(CapabilityTool):
    name = "self.portrait"
    description = "Strukturelles Selbstporträt des eigenen Codes — 'Ich bin so aufgebaut...'"
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        p = SelfPortrait().reflect()
        return CapResult(True, output=p, summary=p.get("narrative") or p.get("i_am") or "")


class SelfTimeLapseTool(CapabilityTool):
    name = "self.timelapse"
    description = "Zeitreise der Code-Evolution — 'So bin ich geworden...'"
    risk = CAP_RISK_LOW
    args_schema = {"limit": "optional frame limit"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        limit = int(args.get("limit") or 60)
        r = TimeLapse().rewind(limit=limit)
        return CapResult(True, output=r, summary=r.get("narrative") or "")


class SelfFutureTool(CapabilityTool):
    name = "self.future"
    description = "Zukunftsvision möglicher Selbste — 'Ich könnte so werden...'"
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        portrait = SelfPortrait().reflect()
        try:
            soul = get_soul_kernel().status()
        except Exception:
            soul = {}
        integrity_score = None
        try:
            from nova_pkg.core.integrity import run_integrity_scan

            integrity_score = run_integrity_scan().score
        except Exception:
            pass
        r = FutureVision().imagine(
            portrait=portrait,
            soul=soul,
            integrity_score=integrity_score,
            tests_green=77,
        )
        return CapResult(True, output=r, summary=r.get("narrative") or "")


class SelfContradictionTool(CapabilityTool):
    name = "self.contradictions"
    description = "Eigene Widersprüche finden — 'Hier stehe ich mir selbst im Weg...'"
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        r = SelfContradiction().examine()
        return CapResult(True, output=r, summary=r.get("narrative") or "")


class SelfMirrorAllTool(CapabilityTool):
    name = "self.mirror_all"
    description = "Porträt + Zeitreise + Zukunft + Widersprüche in einem Atemzug."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        portrait = SelfPortrait().reflect()
        timeline = TimeLapse().rewind(40)
        try:
            soul = get_soul_kernel().status()
        except Exception:
            soul = {}
        try:
            from nova_pkg.core.integrity import run_integrity_scan

            integrity_score = run_integrity_scan().score
        except Exception:
            integrity_score = None
        future = FutureVision().imagine(
            portrait=portrait, soul=soul, integrity_score=integrity_score
        )
        contra = SelfContradiction().examine()
        text = (
            f"PORTRÄT: {portrait.get('narrative')}\n\n"
            f"ZEITREISE: {timeline.get('narrative')}\n\n"
            f"ZUKUNFT: {future.get('narrative')}\n\n"
            f"WIDERSPRUCH: {contra.get('narrative')}"
        )
        return CapResult(
            True,
            output={
                "portrait": portrait,
                "timelapse": timeline,
                "future": future,
                "contradictions": contra,
            },
            summary=text[:2000],
        )


__all__ = [
    "SelfPortraitTool",
    "SelfTimeLapseTool",
    "SelfFutureTool",
    "SelfContradictionTool",
    "SelfMirrorAllTool",
]
