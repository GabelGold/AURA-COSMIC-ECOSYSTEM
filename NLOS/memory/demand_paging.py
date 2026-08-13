"""
H3: Demand Paging for KV-Cache (requires H5 virtual memory concepts).

Simulates page table for KV segments. Swaps to disk on pressure.
"""

import os
import pickle
import time
from pathlib import Path
from typing import Dict, Any, Optional

class DemandPaging:
    def __init__(self, base_dir: Path, ram_limit_mb: int = 256):
        self.base_dir = base_dir / "swap"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.ram_limit = ram_limit_mb * 1024 * 1024  # bytes rough
        self.page_table: Dict[str, Dict[str, Any]] = {}  # page_id -> {"resident": bool, "last_access": float, "data": ...}
        self.resident_size = 0

    def _page_path(self, page_id: str) -> Path:
        return self.base_dir / f"{page_id}.page"

    def load_page(self, page_id: str, data: Any = None) -> Any:
        """Demand page in. Triggers page fault if swapped."""
        now = time.time()
        if page_id not in self.page_table:
            self.page_table[page_id] = {"resident": True, "last_access": now, "data": data}
            self.resident_size += 1
            return data

        entry = self.page_table[page_id]
        entry["last_access"] = now

        if not entry["resident"]:
            # Page fault - load from disk
            path = self._page_path(page_id)
            if path.exists():
                with open(path, "rb") as f:
                    entry["data"] = pickle.load(f)
            entry["resident"] = True
            self.resident_size += 1
            print(f"[DEMAND_PAGING] Page fault: loaded {page_id}")

        return entry.get("data")

    def store_page(self, page_id: str, data: Any):
        """Store or update page. May swap out if pressure."""
        now = time.time()
        if page_id not in self.page_table:
            self.page_table[page_id] = {"resident": True, "last_access": now, "data": data}
            self.resident_size += 1
        else:
            self.page_table[page_id]["data"] = data
            self.page_table[page_id]["last_access"] = now

        self._enforce_ram_limit()

    def _enforce_ram_limit(self):
        if self.resident_size * 1024 * 1024 < self.ram_limit:  # very rough
            return

        # Find oldest resident page
        candidates = [(pid, e) for pid, e in self.page_table.items() if e["resident"]]
        if not candidates:
            return
        candidates.sort(key=lambda x: x[1]["last_access"])
        victim_id, victim = candidates[0]

        # Swap out
        path = self._page_path(victim_id)
        with open(path, "wb") as f:
            pickle.dump(victim["data"], f)
        victim["resident"] = False
        victim["data"] = None  # free memory
        self.resident_size -= 1
        print(f"[DEMAND_PAGING] Swapped out page {victim_id}")

    def get_page_table(self) -> Dict[str, Dict[str, Any]]:
        return {k: {"resident": v["resident"], "last_access": v["last_access"]} for k, v in self.page_table.items()}

# Global
demand_pager = DemandPaging(Path("D:/NaturalLanguageOS/memory"))
