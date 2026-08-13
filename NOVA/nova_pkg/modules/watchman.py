"""
nova_pkg.modules.watchman — background guardian facade.

Responsibility: reminder firing, backup checks, anomaly detection.
Implementation still lives in monolith.Watchman until full extraction.
"""
from __future__ import annotations

from nova_pkg.monolith import Watchman

__all__ = ["Watchman"]
