"""
nova_pkg.core.gate — Approval Gate (security core).

Responsibility:
  - Public ApprovalGate re-export from monolith (live implementation).
  - Pure risk-policy helpers for unit tests and future cut-over.
  - HIGH/CRITICAL remain protected; this module must never weaken that.

Security note (architect):
  The live gate stays in monolith until every dependency (panic, autark,
  peer-forward, feature categories) is extracted. Facades must not open
  a second execution path that bypasses ApprovalGate.request().
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Set

from nova_pkg.core.types import (
    CAP_APPROVAL_ALWAYS,
    CAP_APPROVAL_NEVER,
    CAP_APPROVAL_NO,
    CAP_APPROVAL_YES,
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
)

# Live implementation (Strangler)
from nova_pkg.monolith import ApprovalGate

__all__ = [
    "ApprovalGate",
    "normalize_approval_word",
    "classify_approval_reply",
    "should_require_approval",
    "RISK_ORDER",
]


RISK_ORDER = {
    CAP_RISK_LOW: 0,
    CAP_RISK_MEDIUM: 1,
    CAP_RISK_HIGH: 2,
    CAP_RISK_CRITICAL: 3,
}


def normalize_approval_word(text: str) -> str:
    """Normalize user reply for approval matching."""
    return (text or "").strip().lower()


def classify_approval_reply(text: str) -> Optional[str]:
    """
    Classify a short user reply into approval actions.

    Returns one of: 'yes', 'no', 'always', 'never', or None if unknown.
    Pure function — no I/O.
    """
    t = normalize_approval_word(text)
    if not t:
        return None
    if t in CAP_APPROVAL_ALWAYS:
        return "always"
    if t in CAP_APPROVAL_NEVER:
        return "never"
    if t in CAP_APPROVAL_YES:
        return "yes"
    if t in CAP_APPROVAL_NO:
        return "no"
    # multi-word soft matches
    if t.startswith("ja ") or t in ("mach es", "mach das", "tu es"):
        return "yes"
    if t.startswith("nein") or "abbrechen" in t:
        return "no"
    return None


def should_require_approval(
    risk: str,
    *,
    trusted: bool = False,
    auto_allow_low: bool = True,
    panic: bool = False,
    feature_enabled: bool = True,
) -> Dict[str, Any]:
    """
    Pure policy decision: does this tool need interactive approval?

    This does NOT execute tools. Live execution always goes through
    ApprovalGate.request() in monolith.

    Returns dict with keys: require (bool), decision (str), reason (str).
    """
    if panic:
        return {
            "require": True,
            "decision": "blocked_panic",
            "reason": "panic mode active",
        }
    if not feature_enabled:
        return {
            "require": True,
            "decision": "feature_disabled",
            "reason": "feature category disabled",
        }
    r = (risk or CAP_RISK_MEDIUM).lower()
    level = RISK_ORDER.get(r, RISK_ORDER[CAP_RISK_MEDIUM])
    # CRITICAL always requires approval — even if trusted.
    if level >= RISK_ORDER[CAP_RISK_CRITICAL]:
        return {
            "require": True,
            "decision": "pending",
            "reason": "critical always requires approval",
        }
    if trusted:
        # Trusted tools may auto-run up to HIGH.
        return {
            "require": False,
            "decision": "allow_trusted",
            "reason": "tool is trusted",
        }
    if level <= RISK_ORDER[CAP_RISK_LOW] and auto_allow_low:
        return {
            "require": False,
            "decision": "allow_low",
            "reason": "low risk auto-allow",
        }
    if level >= RISK_ORDER[CAP_RISK_HIGH]:
        return {
            "require": True,
            "decision": "pending",
            "reason": "high/critical risk requires approval",
        }
    # medium: require approval by default (safer variant)
    return {
        "require": True,
        "decision": "pending",
        "reason": "medium risk requires approval",
    }
