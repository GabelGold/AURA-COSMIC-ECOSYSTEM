"""
Background modules: watchman, council, proactive, dream.

Facades re-export live implementations from monolith during Strangler cut-over.
"""
from __future__ import annotations

from nova_pkg.modules.watchman import Watchman
from nova_pkg.modules.council import CouncilResult
from nova_pkg.modules.proactive import ProactiveAnalyzer

__all__ = ["Watchman", "CouncilResult", "ProactiveAnalyzer"]
