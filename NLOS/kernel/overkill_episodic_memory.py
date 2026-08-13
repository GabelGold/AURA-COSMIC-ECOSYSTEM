"""
Overkill-Sprung 2: Episodisches Gedächtnis
Extends hierarchical memory with time-bound "episodes" (like human episodic memory).
"""

from datetime import datetime
from typing import List, Dict, Any

class EpisodicMemory:
    def __init__(self, base_memory):
        self.base = base_memory
        self.episodes = []  # list of {start, end, summary, events}

    def start_episode(self, label: str):
        self.current = {"label": label, "start": datetime.now(), "events": []}
        print(f"[EPISODIC] Episode '{label}' started.")

    def log_event(self, event: str, details: Any = None):
        if hasattr(self, 'current'):
            self.current["events"].append({"time": datetime.now(), "event": event, "details": details})

    def end_episode(self):
        if hasattr(self, 'current'):
            self.current["end"] = datetime.now()
            summary = f"Episode {self.current['label']}: {len(self.current['events'])} events"
            self.current["summary"] = summary
            self.episodes.append(self.current)
            self.base.append_long_term({"type": "episode", "data": self.current})
            print(f"[EPISODIC] Episode ended. {summary}")
            del self.current

    def recall_episode(self, label: str = None) -> List[Dict]:
        if label:
            return [e for e in self.episodes if label in e.get("label", "")]
        return self.episodes
