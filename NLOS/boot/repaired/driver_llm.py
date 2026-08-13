"""
H7: Second LLM (Phi-3 style) as Hardware Driver.

Runs in own thread, handles low-latency hardware decisions.
Reduces load on main Mistral kernel.
"""

import threading
import time
from typing import Any, Dict, Callable, Optional

class DriverLLM:
    def __init__(self, kernel: Any, hardware_interrupts: Any = None):
        self.kernel = kernel  # can be a small model or the main one in sim
        self.hardware = hardware_interrupts
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.stats = {"decisions": 0, "last_decision": None}

    def _driver_loop(self):
        while self.running:
            # Simulate low-latency hardware decisions (e.g. keyboard debounce, timer ack)
            # In real would call small model with very short prompt
            decision = {
                "action": "ack_timer",
                "confidence": 0.95,
                "source": "driver_llm"
            }
            self.stats["decisions"] += 1
            self.stats["last_decision"] = time.time()

            # Optionally feed back to main kernel
            if hasattr(self.kernel, "on_driver_event"):
                self.kernel.on_driver_event(decision)

            time.sleep(0.2)  # "low latency" polling

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._driver_loop, daemon=True)
        self.thread.start()
        print("[DRIVER_LLM] Second model driver thread started (low-latency hardware path)")

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=1)
        print("[DRIVER_LLM] Driver stopped")

    def status(self) -> Dict[str, Any]:
        return self.stats

# Global
driver_llm = None  # will be initialized with main kernel later
