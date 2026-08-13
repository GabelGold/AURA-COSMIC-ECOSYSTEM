"""
R2: LLM AS RUNTIME-REPAIR-ENGINE

Monitors the running OS and uses the LLM to decide on live repairs.
"""

import time
import threading
from typing import Dict, Any, List

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

class RuntimeRepair:
    def __init__(self, llm: Any = None, session: Any = None):
        self.llm = llm
        self.session = session
        self.watchdog_timer = None
        self.repair_queue: List[Dict[str, Any]] = []
        self.running = False
        self.thread = None
        self.history: List[Dict[str, Any]] = []

    def start_monitoring(self):
        self.running = True
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()
        print("[REPAIR] Runtime-Repair-Engine started (1s interval)")

    def stop_monitoring(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
        print("[REPAIR] Runtime-Repair stopped")

    def _monitor_loop(self):
        while self.running:
            try:
                metrics = self._collect_metrics()
                analysis = self.llm.analyze_metrics(metrics) if self.llm else {"action": "NONE"}

                if analysis.get("action") == "REPAIR":
                    component = analysis.get("component", "unknown")
                    hotfix = self.llm.generate_hotfix(component) if self.llm else "# simulated hotfix"
                    self.apply_hotfix(component, hotfix)
                    self.history.append({"ts": time.time(), "action": "REPAIR", "component": component})

                elif analysis.get("action") == "RESTART":
                    self.restart_component(analysis.get("component"))
                    self.history.append({"ts": time.time(), "action": "RESTART", "component": analysis.get("component")})

                elif analysis.get("action") == "THROTTLE":
                    self.reduce_load(analysis.get("percentage", 50))
                    self.history.append({"ts": time.time(), "action": "THROTTLE"})

            except Exception as e:
                # Never crash the repair engine
                pass

            time.sleep(1)

    def _collect_metrics(self) -> Dict[str, Any]:
        metrics = {
            "timestamp": time.time(),
            "error_rate": 0.0,
            "response_time": 65.0,  # probe latency baseline
            "component_status": "healthy"
        }
        if HAS_PSUTIL:
            try:
                metrics["cpu_usage"] = psutil.cpu_percent(interval=0.1)
                metrics["memory_available"] = psutil.virtual_memory().available / (1024*1024)
            except:
                pass
        if self.session and hasattr(self.session, "memory"):
            try:
                metrics["context_usage"] = self.session.memory.get_context_usage_ratio() if hasattr(self.session.memory, "get_context_usage_ratio") else 0.0
            except:
                pass
        return metrics

    def apply_hotfix(self, component: str, hotfix_code: str):
        print(f"[REPAIR] Applying hotfix to {component}")
        # In real would patch the running module
        self.repair_queue.append({"component": component, "hotfix": hotfix_code[:200], "ts": time.time()})

    def restart_component(self, component: str):
        print(f"[REPAIR] Restarting component: {component}")

    def reduce_load(self, percentage: int):
        print(f"[REPAIR] Throttling system load to {percentage}%")

    def get_history(self) -> List[Dict[str, Any]]:
        return self.history
