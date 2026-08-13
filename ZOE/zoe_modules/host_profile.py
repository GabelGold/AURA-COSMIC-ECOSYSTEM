"""Re-export host_profile for callers that add ZOE/ to sys.path."""
from __future__ import annotations

import sys
from pathlib import Path

_ZOE = Path(__file__).resolve().parents[1]
if str(_ZOE) not in sys.path:
    sys.path.insert(0, str(_ZOE))

from zoe_engine import host_profile  # noqa: E402

__all__ = ["host_profile"]
