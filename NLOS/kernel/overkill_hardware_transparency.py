"""
Overkill-Sprung 3: Hardware-Transparenz
Makes all hardware state (CPU, RAM, disks, interrupts) directly queryable and "visible" to the LLM kernel as natural language facts.
"""

import psutil
from typing import Dict, Any

class HardwareTransparency:
    def __init__(self):
        self.last_scan = {}

    def scan(self) -> Dict[str, Any]:
        data = {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory": {
                "total_gb": psutil.virtual_memory().total / (1024**3),
                "available_gb": psutil.virtual_memory().available / (1024**3),
                "percent": psutil.virtual_memory().percent
            },
            "disks": [{"device": d.device, "mount": d.mountpoint, "percent": psutil.disk_usage(d.mountpoint).percent} for d in psutil.disk_partitions() if d.fstype],
            "interrupts": "See event_bus for recent hardware events",
            "timestamp": str(__import__("datetime").datetime.now())
        }
        self.last_scan = data
        return data

    def to_natural_language(self) -> str:
        d = self.last_scan or self.scan()
        return (f"Hardware state: CPU at {d['cpu_percent']}%. "
                f"Memory {d['memory']['available_gb']:.1f}GB free of {d['memory']['total_gb']:.1f}GB. "
                f"Disks: {', '.join([f'{x['device']} {x['percent']}%' for x in d['disks']])}. "
                f"Last updated: {d['timestamp']}")
