"""
nova_pkg.core.drivers — user-mode hardware drivers for NOVA.

These are NOT Windows .sys kernel drivers (signing/boot risk).
They are privileged-capability drivers: optimal control of CPU, disk,
network, and display from user space — what NOVA can safely own.
"""
from __future__ import annotations

from nova_pkg.core.drivers.cpu_driver import CpuDriver
from nova_pkg.core.drivers.disk_driver import DiskDriver
from nova_pkg.core.drivers.net_driver import NetDriver
from nova_pkg.core.drivers.display_driver import DisplayDriver
from nova_pkg.core.drivers.registry import DriverRegistry, get_driver_registry

__all__ = [
    "CpuDriver",
    "DiskDriver",
    "NetDriver",
    "DisplayDriver",
    "DriverRegistry",
    "get_driver_registry",
]
