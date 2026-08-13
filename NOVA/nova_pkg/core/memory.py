"""
nova_pkg.core.memory — memory facade.

Currently re-exports NovaMemory/Turn from monolith (Strangler step).
Further split: turns.py, facts.py, search.py (planned).
"""
from __future__ import annotations

from nova_pkg.monolith import NovaMemory, Turn

__all__ = ["NovaMemory", "Turn"]
