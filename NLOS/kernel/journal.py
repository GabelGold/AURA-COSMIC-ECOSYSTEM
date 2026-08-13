"""
H6: Journaling Storage with Write-Ahead Log (WAL).

All persistent facts go through journal for crash safety.
"""

import json
import time
from pathlib import Path
from typing import Dict, Any, List

class Journal:
    def __init__(self, base_dir: Path):
        self.log_path = base_dir / "storage" / "wal.log"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_log()

    def _ensure_log(self):
        if not self.log_path.exists():
            self.log_path.touch()

    def append(self, operation: str, key: str, value: Any, justification: str = ""):
        entry = {
            "ts": time.time(),
            "op": operation,
            "key": key,
            "value": value,
            "justification": justification
        }
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def replay(self) -> List[Dict[str, Any]]:
        """Replay log to reconstruct state (for recovery)."""
        recovered = []
        if not self.log_path.exists():
            return recovered
        with open(self.log_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line.strip())
                    recovered.append(entry)
                except:
                    pass
        return recovered

    def recover_into(self, facts: Dict[str, Any]):
        """Apply replayed entries to a facts dict."""
        for entry in self.replay():
            if entry["op"] == "write":
                facts[entry["key"]] = {
                    "value": entry["value"],
                    "justification": entry.get("justification", ""),
                    "ts": entry["ts"]
                }

    def clear(self):
        """For testing / after successful recovery."""
        if self.log_path.exists():
            self.log_path.unlink()
            self._ensure_log()

# Global
journal = Journal(Path("D:/NaturalLanguageOS"))
