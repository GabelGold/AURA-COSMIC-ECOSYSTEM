"""
nova_pkg.ultimate — Launchpad + Command Bridge (Ultimate Edition).

Beauty + power: glass UI, app tiles, Nova control, usage learning.
"""
from __future__ import annotations

from nova_pkg.ultimate.catalog import AppCatalog, AppTile
from nova_pkg.ultimate.launcher import launch_tile, stop_process_by_name
from nova_pkg.ultimate.service import ultimate_payload, record_launch, search_tiles

__all__ = [
    "AppCatalog",
    "AppTile",
    "launch_tile",
    "stop_process_by_name",
    "ultimate_payload",
    "record_launch",
    "search_tiles",
]
