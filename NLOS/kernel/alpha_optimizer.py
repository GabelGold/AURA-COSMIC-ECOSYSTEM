"""
H9: Dynamic Probe Alpha Adaption.

Self-optimizing safety threshold based on historical errors.
"""

import time
from typing import List, Dict, Any
from collections import deque

class AlphaOptimizer:
    def __init__(self, initial_alpha: float = 0.0):
        self.alpha = initial_alpha
        self.history: deque = deque(maxlen=200)  # (was_safe_by_main, was_vetoed, outcome)
        self.false_positives = 0  # allowed bad actions
        self.false_negatives = 0  # blocked good actions

    def record_decision(self, main_said_safe: bool, veto_said_dangerous: bool, actual_outcome: str):
        """
        actual_outcome: "good" or "bad"
        """
        self.history.append({
            "ts": time.time(),
            "main_safe": main_said_safe,
            "veto_dangerous": veto_said_dangerous,
            "outcome": actual_outcome
        })

        if main_said_safe and actual_outcome == "bad":
            self.false_positives += 1
        if not main_said_safe and actual_outcome == "good":
            self.false_negatives += 1

    def optimize(self) -> float:
        total = len(self.history)
        if total < 20:
            return self.alpha

        error_rate = (self.false_positives + self.false_negatives) / max(1, total)

        # Simple gradient: increase alpha (more strict) on false positives
        if self.false_positives > self.false_negatives:
            self.alpha = min(1.5, self.alpha + 0.05)
        else:
            self.alpha = max(-0.5, self.alpha - 0.03)

        # Reset counters periodically
        if total > 150:
            self.false_positives = max(0, self.false_positives - 30)
            self.false_negatives = max(0, self.false_negatives - 30)

        return round(self.alpha, 3)

    def get_history(self, n: int = 10) -> List[Dict[str, Any]]:
        return list(self.history)[-n:]

    def status(self) -> Dict[str, Any]:
        return {
            "current_alpha": self.alpha,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
            "samples": len(self.history)
        }

# Global
alpha_optimizer = AlphaOptimizer()
