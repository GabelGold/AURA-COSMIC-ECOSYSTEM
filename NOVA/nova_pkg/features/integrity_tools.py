"""
nova_pkg.features.integrity_tools — self-model / integrity scan tools.

Gamechanger: NOVA can prove structural truth about its own modular cut.
"""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CapResult
from nova_pkg.core.tools_base import CapabilityTool, MemoryBackedTool
from nova_pkg.core.integrity import format_report_text, run_integrity_scan


class NovaIntegrityScanTool(CapabilityTool):
    """Structural integrity of extracted capabilities + PathGuard self-test."""

    name = "nova.integrity_scan"
    description = (
        "Capability Integrity Sentinel: scannt alle extrahierten Tools "
        "(name/risk/execute), prüft CapResult-Dualität und PathGuard. "
        "Score 0-100. Read-only."
    )
    risk = CAP_RISK_LOW
    args_schema = {
        "verbose": "optional 1 = alle Findings inkl. info",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        verbose = str(args.get("verbose") or "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        report = run_integrity_scan()
        data = report.to_dict()
        if not verbose:
            data["findings"] = [
                f for f in data["findings"] if f.get("severity") in ("critical", "warn")
            ]
        text = format_report_text(report)
        # optional memory note
        return CapResult(
            True,
            output=data,
            summary=text[:1500],
            meta={"score": report.score, "ok": report.ok},
        )


class NovaCapabilityMapTool(CapabilityTool):
    """Living map of extracted tool names grouped by module prefix."""

    name = "nova.capability_map"
    description = (
        "Lebende Karte aller extrahierten Package-Tools (Prefix → Liste). "
        "Zeigt was NOVA modular besitzt — nicht was das LLM halluziniert."
    )
    risk = CAP_RISK_LOW
    args_schema = {"prefix": "optional filter z.B. fs oder nova"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            from nova_pkg.features import ALL_FEATURE_TOOL_CLASSES
        except Exception as exc:
            return CapResult(False, error=str(exc))
        pref = str(args.get("prefix") or "").strip().lower()
        groups: Dict[str, list] = {}
        for cls in ALL_FEATURE_TOOL_CLASSES:
            name = getattr(cls, "name", "") or ""
            if not name:
                continue
            if pref and not name.startswith(pref):
                continue
            root = name.split(".", 1)[0]
            groups.setdefault(root, []).append(
                {
                    "name": name,
                    "risk": getattr(cls, "risk", "?"),
                    "class": cls.__name__,
                    "module": cls.__module__,
                }
            )
        for k in groups:
            groups[k] = sorted(groups[k], key=lambda x: x["name"])
        total = sum(len(v) for v in groups.values())
        lines = [f"🗺 Capability Map — {total} tools, {len(groups)} prefixes"]
        for k in sorted(groups.keys()):
            lines.append(f"  {k}.*  ({len(groups[k])})")
        return CapResult(
            True,
            output={"groups": groups, "total": total},
            summary="\n".join(lines),
        )


__all__ = ["NovaIntegrityScanTool", "NovaCapabilityMapTool"]
