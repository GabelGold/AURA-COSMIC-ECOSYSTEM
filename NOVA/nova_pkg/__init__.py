"""
nova_pkg — modular NOVA package (Strangler Fig architecture).

Lightweight package init: types only. Heavy symbols (NovaMemory, gate, chat)
are available via submodules or lazy __getattr__ so that
`from nova_pkg.core.types import CapResult` does not load the 4MB monolith.

See docs/REFACTORING_PLAN.md.
"""
from __future__ import annotations

from typing import Any

__version__ = "9.0.0-modular"

# Safe lightweight exports (no monolith)
from nova_pkg.core.types import (  # noqa: F401
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)

__all__ = [
    "__version__",
    "CapResult",
    "CAP_RISK_LOW",
    "CAP_RISK_MEDIUM",
    "CAP_RISK_HIGH",
    "CAP_RISK_CRITICAL",
    "NovaMemory",
    "Turn",
    "ApprovalGate",
    "select_backend",
    "pattern_intent_router",
    "grounded_chat",
]

_LAZY_MONOLITH = {
    "NovaMemory",
    "Turn",
    "ApprovalGate",
    "select_backend",
    "pattern_intent_router",
    "grounded_chat",
}


def __getattr__(name: str) -> Any:
    """Lazy-load heavy symbols from monolith on first access."""
    if name in _LAZY_MONOLITH:
        from nova_pkg import monolith as _m

        val = getattr(_m, name)
        globals()[name] = val
        return val
    raise AttributeError(f"module 'nova_pkg' has no attribute {name!r}")
