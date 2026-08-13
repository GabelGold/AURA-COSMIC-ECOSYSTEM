"""
nova_pkg.core.integrity — Capability Integrity Sentinel.

NOVA becomes self-aware of its modular cut:
  - Every extracted tool class is inventoried (name, risk, module, callable).
  - Duplicate tool names, missing execute(), invalid risk levels are flagged.
  - CapResult dual-definition risk is detected.
  - PathGuard self-check proves delete policy blocks system trees.
  - Produces a score 0–100 and a machine-readable report.

This is not a toy health ping — it is structural truth about the agent.
"""
from __future__ import annotations

import importlib
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set

from nova_pkg.core.types import (
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)

VALID_RISKS = {CAP_RISK_LOW, CAP_RISK_MEDIUM, CAP_RISK_HIGH, CAP_RISK_CRITICAL}


@dataclass
class IntegrityFinding:
    severity: str  # info | warn | critical
    code: str
    message: str
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "meta": self.meta,
        }


@dataclass
class IntegrityReport:
    score: int
    findings: List[IntegrityFinding]
    tools_scanned: int
    tool_names: List[str]
    modules: Dict[str, int]
    duration_ms: int
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "ok": self.ok,
            "tools_scanned": self.tools_scanned,
            "tool_names": self.tool_names,
            "modules": self.modules,
            "duration_ms": self.duration_ms,
            "findings": [f.to_dict() for f in self.findings],
            "critical": sum(1 for f in self.findings if f.severity == "critical"),
            "warn": sum(1 for f in self.findings if f.severity == "warn"),
            "info": sum(1 for f in self.findings if f.severity == "info"),
        }


def _scan_tool_classes(classes: Sequence[type]) -> tuple:
    findings: List[IntegrityFinding] = []
    names: List[str] = []
    modules: Dict[str, int] = {}
    seen: Dict[str, str] = {}

    for cls in classes:
        mod = getattr(cls, "__module__", "?")
        modules[mod] = modules.get(mod, 0) + 1
        name = getattr(cls, "name", None)
        risk = getattr(cls, "risk", None)
        cname = getattr(cls, "__name__", str(cls))

        if not name or not isinstance(name, str):
            findings.append(
                IntegrityFinding(
                    "critical",
                    "missing_name",
                    f"{cname} has no string .name",
                    {"class": cname, "module": mod},
                )
            )
            continue
        names.append(name)

        if name in seen:
            findings.append(
                IntegrityFinding(
                    "critical",
                    "duplicate_name",
                    f"duplicate tool name {name!r}",
                    {"class": cname, "other_module": seen[name], "module": mod},
                )
            )
        else:
            seen[name] = mod

        if risk not in VALID_RISKS:
            findings.append(
                IntegrityFinding(
                    "critical",
                    "invalid_risk",
                    f"{name} risk={risk!r} not in {sorted(VALID_RISKS)}",
                    {"class": cname, "risk": risk},
                )
            )

        execute = getattr(cls, "execute", None)
        if not callable(execute):
            findings.append(
                IntegrityFinding(
                    "critical",
                    "missing_execute",
                    f"{name} has no callable execute()",
                    {"class": cname},
                )
            )

        # HIGH/CRITICAL without description is a doc smell
        desc = getattr(cls, "description", "") or ""
        if risk in (CAP_RISK_HIGH, CAP_RISK_CRITICAL) and len(desc) < 8:
            findings.append(
                IntegrityFinding(
                    "warn",
                    "thin_description",
                    f"{name} is {risk} but description is thin",
                    {"class": cname},
                )
            )

    return findings, names, modules


def _check_capresult_unity() -> List[IntegrityFinding]:
    findings: List[IntegrityFinding] = []
    # package CapResult
    pkg = CapResult
    try:
        from nova_pkg import monolith as m

        mono_cr = getattr(m, "CapResult", None)
        if mono_cr is not None and mono_cr is not pkg:
            findings.append(
                IntegrityFinding(
                    "warn",
                    "dual_capresult",
                    "monolith.CapResult is a different class than nova_pkg.core.types.CapResult",
                    {
                        "pkg": f"{pkg.__module__}.{pkg.__name__}",
                        "mono": f"{mono_cr.__module__}.{mono_cr.__name__}",
                    },
                )
            )
        else:
            findings.append(
                IntegrityFinding(
                    "info",
                    "capresult_ok",
                    "CapResult unity check passed (same object or mono missing)",
                )
            )
    except Exception as exc:
        findings.append(
            IntegrityFinding(
                "warn",
                "capresult_check_failed",
                f"could not import monolith for CapResult check: {exc}",
            )
        )
    return findings


def _check_pathguard() -> List[IntegrityFinding]:
    findings: List[IntegrityFinding] = []
    try:
        from nova_pkg.core.pathguard import assert_safe_delete, check_path

        # Must block Windows tree delete
        for candidate in (r"C:\Windows\System32\drivers", r"C:\Windows", r"C:\\"):
            d = assert_safe_delete(candidate) if candidate != r"C:\\" else check_path(
                candidate, operation="delete"
            )
            # System32 may not "exist" check — use operation delete without must_exist for roots
            d2 = check_path(candidate, operation="delete", must_exist=False)
            if d2.allowed:
                findings.append(
                    IntegrityFinding(
                        "critical",
                        "pathguard_fail_open",
                        f"PathGuard ALLOWED delete on protected path: {candidate}",
                        d2.to_dict(),
                    )
                )
            else:
                findings.append(
                    IntegrityFinding(
                        "info",
                        "pathguard_blocks",
                        f"PathGuard correctly blocks {candidate}: {d2.reason}",
                    )
                )
        # Temp write should be allowed
        import tempfile
        from pathlib import Path as _P

        tmp = str(_P(tempfile.gettempdir()) / "nova_integrity_probe.txt")
        w = check_path(tmp, operation="write")
        if not w.allowed:
            findings.append(
                IntegrityFinding(
                    "warn",
                    "pathguard_blocks_temp",
                    f"PathGuard blocked temp write (may be over-strict): {w.reason}",
                    w.to_dict(),
                )
            )
        else:
            findings.append(
                IntegrityFinding("info", "pathguard_temp_ok", "temp write allowed")
            )
    except Exception as exc:
        findings.append(
            IntegrityFinding(
                "critical",
                "pathguard_error",
                f"PathGuard self-check crashed: {exc}",
            )
        )
    return findings


def _score(findings: List[IntegrityFinding], tools_scanned: int) -> int:
    score = 100
    for f in findings:
        if f.severity == "critical":
            score -= 15
        elif f.severity == "warn":
            score -= 5
        # info: 0
    if tools_scanned < 10:
        score -= 20
    return max(0, min(100, score))


def run_integrity_scan(
    classes: Optional[Sequence[type]] = None,
) -> IntegrityReport:
    """Run full capability integrity scan. Returns IntegrityReport."""
    t0 = time.perf_counter()
    findings: List[IntegrityFinding] = []

    if classes is None:
        try:
            from nova_pkg.features import ALL_FEATURE_TOOL_CLASSES

            classes = list(ALL_FEATURE_TOOL_CLASSES)
        except Exception as exc:
            findings.append(
                IntegrityFinding(
                    "critical",
                    "no_registry",
                    f"cannot load ALL_FEATURE_TOOL_CLASSES: {exc}",
                )
            )
            classes = []

    f1, names, modules = _scan_tool_classes(classes)
    findings.extend(f1)
    findings.extend(_check_capresult_unity())
    findings.extend(_check_pathguard())

    # modular coverage signal
    if len(names) >= 100:
        findings.append(
            IntegrityFinding(
                "info",
                "modular_depth",
                f"{len(names)} extracted tools in package — modular cut is deep",
            )
        )
    elif len(names) < 30:
        findings.append(
            IntegrityFinding(
                "warn",
                "shallow_extract",
                f"only {len(names)} extracted tools — monolith still owns most capabilities",
            )
        )

    score = _score(findings, len(names))
    duration = int((time.perf_counter() - t0) * 1000)
    ok = score >= 70 and not any(f.severity == "critical" and f.code == "pathguard_fail_open" for f in findings)

    return IntegrityReport(
        score=score,
        findings=findings,
        tools_scanned=len(names),
        tool_names=sorted(set(names)),
        modules=modules,
        duration_ms=duration,
        ok=ok,
    )


def format_report_text(report: IntegrityReport) -> str:
    """Human-readable multi-line summary."""
    d = report.to_dict()
    lines = [
        f"🛡 NOVA Capability Integrity — score {report.score}/100 ({'OK' if report.ok else 'ATTENTION'})",
        f"  tools_scanned: {report.tools_scanned}",
        f"  modules: {len(report.modules)}",
        f"  findings: critical={d['critical']} warn={d['warn']} info={d['info']}",
        f"  duration_ms: {report.duration_ms}",
        "",
    ]
    for f in report.findings:
        if f.severity == "info":
            continue
        icon = "🔴" if f.severity == "critical" else "🟡"
        lines.append(f"  {icon} [{f.code}] {f.message}")
    if d["critical"] == 0 and d["warn"] == 0:
        lines.append("  ✅ no critical/warn findings")
    return "\n".join(lines)


__all__ = [
    "IntegrityFinding",
    "IntegrityReport",
    "run_integrity_scan",
    "format_report_text",
    "VALID_RISKS",
]
