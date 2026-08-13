"""
nova_pkg.core.types — shared DTOs and risk constants.

Responsibility: CapResult, capability risk levels, approval word sets.
No I/O, no memory, no network.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

CAP_RISK_LOW = "low"
CAP_RISK_MEDIUM = "medium"
CAP_RISK_HIGH = "high"
CAP_RISK_CRITICAL = "critical"

CAP_AUTO_ALLOW_LOW_DEFAULT = True

CAP_APPROVAL_YES = {
    "ja", "yes", "y", "ok", "okay", "klar", "jo", "jep",
    "approve", "approved", "go", "do it", "mach", "machen", "los",
}
CAP_APPROVAL_NO = {
    "nein", "no", "n", "nope", "stop", "abbrechen", "cancel",
    "deny", "denied", "lass", "lass es", "nicht",
}
CAP_APPROVAL_ALWAYS = {"immer", "always", "trust"}
CAP_APPROVAL_NEVER = {"nie", "never", "blacklist"}


@dataclass
class CapResult:
    """Result of a capability execution (serializable)."""

    success: bool
    output: Any = None
    error: Optional[str] = None
    summary: str = ""
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "summary": self.summary,
            "meta": self.meta,
        }


@dataclass
class Turn:
    """Chat turn DTO (compat with monolith)."""

    role: str
    content: str
    ts: str = ""
    backend: str = ""
    meta: Optional[Dict[str, Any]] = None
