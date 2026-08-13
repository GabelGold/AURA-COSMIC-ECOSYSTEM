"""Driver registry — single entry to all user-mode drivers."""
from __future__ import annotations

import threading
from typing import Any, Dict

from nova_pkg.core.drivers.cpu_driver import CpuDriver
from nova_pkg.core.drivers.disk_driver import DiskDriver
from nova_pkg.core.drivers.net_driver import NetDriver
from nova_pkg.core.drivers.display_driver import DisplayDriver


class DriverRegistry:
    def __init__(self) -> None:
        self.cpu = CpuDriver()
        self.disk = DiskDriver()
        self.net = NetDriver()
        self.display = DisplayDriver()

    def all_status(self) -> Dict[str, Any]:
        return {
            "cpu": self.cpu.status(),
            "disk": self.disk.status(),
            "net": self.net.status(),
            "display": self.display.status(),
        }

    def optimize_process(self) -> Dict[str, Any]:
        """Apply safe process-level optimizations for NOVA workloads."""
        workers = self.cpu.recommend_workers(heavy=False)
        prio = self.cpu.set_process_priority("above")
        scratch = self.disk.preferred_scratch()
        return {
            "workers": workers,
            "priority": prio,
            "scratch": scratch,
            "display": self.display.probe(),
            "net": {
                "nova_up": self.net.status().get("nova_up"),
                "ollama_up": self.net.status().get("ollama_up"),
            },
        }


_REG: DriverRegistry | None = None
_LOCK = threading.Lock()


def get_driver_registry() -> DriverRegistry:
    global _REG
    with _LOCK:
        if _REG is None:
            _REG = DriverRegistry()
        return _REG
