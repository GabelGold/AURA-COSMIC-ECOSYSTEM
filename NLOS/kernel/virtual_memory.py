"""
H5: Virtual Memory Isolation per Process.

Each process has its own address space simulation.
Access to foreign memory -> "Segmentation Fault".
"""

from typing import Dict, Any, Optional
import time

class VirtualMemory:
    def __init__(self):
        self.address_spaces: Dict[int, Dict[str, Any]] = {}  # pid -> {"pages": {}, "size": int}

    def create_address_space(self, pid: int):
        self.address_spaces[pid] = {
            "pages": {},      # virtual_page -> data
            "size": 0,
            "created": time.time()
        }

    def write(self, pid: int, vaddr: str, data: Any) -> bool:
        if pid not in self.address_spaces:
            self.create_address_space(pid)
        space = self.address_spaces[pid]
        space["pages"][vaddr] = data
        space["size"] += 1
        return True

    def read(self, pid: int, vaddr: str, requester_pid: Optional[int] = None) -> Any:
        if pid not in self.address_spaces:
            raise MemoryError(f"Segmentation Fault: PID {pid} has no address space")

        space = self.address_spaces[pid]

        # Isolation check: only owner or explicitly allowed (for now strict)
        if requester_pid is not None and requester_pid != pid:
            # In real would check permissions / shared mappings
            raise MemoryError(f"Segmentation Fault: PID {requester_pid} tried to access {pid}:{vaddr}")

        if vaddr not in space["pages"]:
            # Page fault simulation - could integrate with demand_paging
            raise MemoryError(f"Page Fault: {vaddr} not resident for PID {pid}")

        return space["pages"][vaddr]

    def get_map(self, pid: int) -> Dict[str, Any]:
        if pid not in self.address_spaces:
            return {}
        space = self.address_spaces[pid]
        return {
            "pid": pid,
            "pages": list(space["pages"].keys()),
            "size": space["size"],
            "age": time.time() - space["created"]
        }

# Global
virtual_memory = VirtualMemory()
