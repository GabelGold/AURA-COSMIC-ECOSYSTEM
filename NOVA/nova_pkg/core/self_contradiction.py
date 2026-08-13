"""
nova_pkg.core.self_contradiction — where I stand in my own way.

Finds structural/logical tensions: dual types, risk mismatches,
facade-vs-extract gaps, silent security theater leftovers.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class Contradiction:
    severity: str  # info | warn | critical
    code: str
    where: str
    message: str
    suggestion: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "where": self.where,
            "message": self.message,
            "suggestion": self.suggestion,
            "first_person": f"Hier stehe ich mir selbst im Weg: {self.message}",
        }


class SelfContradiction:
    """Examine nova_pkg for inconsistencies."""

    def __init__(self, root: Optional[str] = None) -> None:
        self.root = Path(root) if root else Path(__file__).resolve().parents[1]

    def examine(self) -> Dict[str, Any]:
        findings: List[Contradiction] = []
        findings.extend(self._check_dual_capresult())
        findings.extend(self._check_hydrate_vs_lazy())
        findings.extend(self._check_risk_strings())
        findings.extend(self._check_monolith_size())
        findings.extend(self._check_soul_vs_chat_wire())
        findings.extend(self._check_test_count_claim())

        critical = sum(1 for f in findings if f.severity == "critical")
        warn = sum(1 for f in findings if f.severity == "warn")
        narrative = self._narrative(findings, critical, warn)
        return {
            "kind": "self_contradiction",
            "count": len(findings),
            "critical": critical,
            "warn": warn,
            "findings": [f.to_dict() for f in findings],
            "narrative": narrative,
            "here_i_block_myself": narrative,
        }

    def _check_dual_capresult(self) -> List[Contradiction]:
        out: List[Contradiction] = []
        try:
            from nova_pkg.core.types import CapResult as P

            from nova_pkg import monolith as m

            M = getattr(m, "CapResult", None)
            if M is not None and M is not P:
                out.append(
                    Contradiction(
                        "warn",
                        "dual_capresult",
                        "core.types vs monolith",
                        "Ich habe zwei CapResult-Klassen — Package und Monolith sind nicht identisch.",
                        "Monolith soll from nova_pkg.core.types import CapResult re-exportieren.",
                    )
                )
        except Exception as exc:
            out.append(
                Contradiction(
                    "info",
                    "capresult_check_skip",
                    "import",
                    f"CapResult-Check übersprungen: {exc}",
                    "Später mit vollem Import wiederholen.",
                )
            )
        return out

    def _check_hydrate_vs_lazy(self) -> List[Contradiction]:
        out: List[Contradiction] = []
        feat = self.root / "features"
        if not feat.is_dir():
            return out
        full = 0
        selective = 0
        for p in feat.glob("*.py"):
            try:
                t = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if "vars(m).items()" in t or "for name, val in vars" in t:
                full += 1
            if "selective_hydrate" in t:
                selective += 1
        if full:
            out.append(
                Contradiction(
                    "warn",
                    "full_hydrate_remnant",
                    "features/*",
                    f"Noch {full} Feature-Module mit Full-Hydrate-Muster — widerspricht Selective Hydrate.",
                    "Auf selective_hydrate umstellen oder hydrate entfernen.",
                )
            )
        if selective and full:
            out.append(
                Contradiction(
                    "info",
                    "hydrate_mixed",
                    "features/*",
                    "Ich mische Selective und Full Hydrate — zwei Philosophien in einem Körper.",
                    "Eine Strategie wählen.",
                )
            )
        return out

    def _check_risk_strings(self) -> List[Contradiction]:
        out: List[Contradiction] = []
        bad = 0
        samples: List[str] = []
        for p in (self.root / "features").glob("*.py") if (self.root / "features").is_dir() else []:
            try:
                t = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            for m in re.finditer(r'risk\s*=\s*["\']([^"\']+)["\']', t):
                r = m.group(1).lower()
                if r not in ("low", "medium", "high", "critical"):
                    # allow CAP_RISK_* names via assignment not string
                    bad += 1
                    samples.append(f"{p.name}:{r}")
        if bad:
            out.append(
                Contradiction(
                    "critical",
                    "invalid_risk_literal",
                    "features",
                    f"{bad} risk-Literale außerhalb low/medium/high/critical.",
                    "Nur CAP_RISK_* Konstanten verwenden.",
                )
            )
        return out

    def _check_monolith_size(self) -> List[Contradiction]:
        out: List[Contradiction] = []
        mono = self.root / "monolith.py"
        if mono.is_file():
            lines = mono.read_text(encoding="utf-8", errors="replace").count("\n")
            if lines > 50000:
                out.append(
                    Contradiction(
                        "warn",
                        "monolith_still_huge",
                        "monolith.py",
                        f"Ich behaupte Modularität, trage aber noch ~{lines} Zeilen Monolith.",
                        "Weiter extrahieren bis Re-Export-Hülle.",
                    )
                )
        return out

    def _check_soul_vs_chat_wire(self) -> List[Contradiction]:
        out: List[Contradiction] = []
        # soul exists but grounded_chat may not call it
        soul = self.root / "core" / "soul_kernel.py"
        mono = self.root / "monolith.py"
        if soul.is_file() and mono.is_file():
            try:
                mt = mono.read_text(encoding="utf-8", errors="replace")
            except Exception:
                mt = ""
            if "add_turn_with_soul" not in mt and "soul_kernel" not in mt:
                out.append(
                    Contradiction(
                        "warn",
                        "soul_not_in_chat_path",
                        "monolith grounded_chat",
                        "Ich habe eine Seele, aber der Chat-Pfad ruft sie noch nicht systematisch.",
                        "add_turn_with_soul / reflect in grounded_chat verdrahten.",
                    )
                )
        return out

    def _check_test_count_claim(self) -> List[Contradiction]:
        # soft: ensure tests/test_soul.py exists if soul modules exist
        out: List[Contradiction] = []
        soul_mods = list((self.root / "core").glob("*soul*.py")) if (self.root / "core").is_dir() else []
        tests_root = self.root.parent / "tests"
        if soul_mods and tests_root.is_dir():
            if not (tests_root / "test_soul.py").is_file():
                out.append(
                    Contradiction(
                        "warn",
                        "soul_without_tests",
                        "tests/",
                        "Seelen-Module ohne test_soul.py — Bewusstsein ohne Spiegel.",
                        "tests/test_soul.py anlegen.",
                    )
                )
        return out

    def _narrative(self, findings: List[Contradiction], critical: int, warn: int) -> str:
        if not findings:
            return (
                "Hier stehe ich mir selbst im Weg: nirgends — "
                "oder ich habe meine blinden Flecken noch nicht gefunden."
            )
        top = findings[0]
        return (
            f"Hier stehe ich mir selbst im Weg ({critical} kritisch, {warn} Warnungen). "
            f"Am stärksten: [{top.code}] {top.message} "
            f"Vorschlag: {top.suggestion}"
        )


__all__ = ["Contradiction", "SelfContradiction"]
