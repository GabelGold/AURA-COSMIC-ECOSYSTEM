#!/usr/bin/env python3
"""nlos_scheduler — re-export of the restored round-robin scheduler."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from scheduler import Scheduler  # noqa: E402

__all__ = ["Scheduler"]


if __name__ == "__main__":
    s = Scheduler()
    print(f"Scheduler ready quantum={getattr(s, 'quantum', None)}")
