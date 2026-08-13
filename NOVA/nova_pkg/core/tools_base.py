"""
nova_pkg.core.tools_base — capability tool base types.

Full tool implementations remain in monolith until feature modules cut over.
This module owns CapResult re-export and CapabilityTool protocol surface.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from nova_pkg.core.types import (
    CAP_RISK_CRITICAL,
    CAP_RISK_HIGH,
    CAP_RISK_LOW,
    CAP_RISK_MEDIUM,
    CapResult,
)


class CapabilityTool:
    """Minimal tool interface (mirrors monolith CapabilityTool)."""

    name: str = ""
    description: str = ""
    risk: str = CAP_RISK_LOW
    args_schema: Dict[str, str] = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        raise NotImplementedError


class MemoryBackedTool(CapabilityTool):
    """Tool with memory injection."""

    def __init__(self, memory: Any) -> None:
        self.memory = memory


def get_registry():
    """Return live CapabilityRegistry from monolith (compat)."""
    from nova_pkg import monolith as m
    return getattr(m, "_CAP_REGISTRY", None)
