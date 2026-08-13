"""
NOVA core: memory, backends, tools, gate, config.

Lightweight init — only types are imported eagerly. Heavy symbols
(NovaMemory, ApprovalGate) load lazily to avoid pulling the monolith
when importing CapResult / CapabilityTool.
"""
from __future__ import annotations

from typing import Any

from nova_pkg.core.types import (
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)

__all__ = [
    "CapResult",
    "NovaMemory",
    "Turn",
    "ApprovalGate",
    "CAP_RISK_LOW",
    "CAP_RISK_MEDIUM",
    "CAP_RISK_HIGH",
    "CAP_RISK_CRITICAL",
]

_LAZY = {
    "NovaMemory": ("nova_pkg.core.memory", "NovaMemory"),
    "Turn": ("nova_pkg.core.memory", "Turn"),
    "ApprovalGate": ("nova_pkg.core.gate", "ApprovalGate"),
}


def __getattr__(name: str) -> Any:
    if name in _LAZY:
        mod_name, attr = _LAZY[name]
        import importlib

        mod = importlib.import_module(mod_name)
        val = getattr(mod, attr)
        globals()[name] = val
        return val
    raise AttributeError(f"module 'nova_pkg.core' has no attribute {name!r}")
