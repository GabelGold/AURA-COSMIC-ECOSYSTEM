"""
H2: Preemptive Multitasking (Round-Robin Scheduler)

Manages multiple forked kernels with time slices.
"""

import time
import threading
from typing import Dict, Any, Optional, List
from collections import deque

class Scheduler:
    def __init__(self, quantum_ms: int = 50):
        self.quantum = quantum_ms / 1000.0
        self.processes: Dict[int, Dict[str, Any]] = {}  # pid -> {"kernel": ..., "queue": ...}
        self.ready_queue: deque = deque()
        self.running_pid: Optional[int] = None
        self.running = False
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def add_process(self, pid: int, kernel: Any):
        with self._lock:
            self.processes[pid] = {
                "kernel": kernel,
                "state": "ready",
                "last_run": time.time(),
                "slices": 0
            }
            if pid not in self.ready_queue:
                self.ready_queue.append(pid)

    def remove_process(self, pid: int):
        with self._lock:
            self.processes.pop(pid, None)
            try:
                self.ready_queue.remove(pid)
            except ValueError:
                pass
            if self.running_pid == pid:
                self.running_pid = None

    def set_quantum(self, ms: int):
        self.quantum = ms / 1000.0

    def _context_switch(self):
        with self._lock:
            if self.running_pid is not None:
                # "Save" state (in our case just mark)
                if self.running_pid in self.processes:
                    self.processes[self.running_pid]["state"] = "ready"
                    if self.running_pid not in self.ready_queue:
                        self.ready_queue.append(self.running_pid)

            # Pick next
            if self.ready_queue:
                next_pid = self.ready_queue.popleft()
                if next_pid in self.processes:
                    self.processes[next_pid]["state"] = "running"
                    self.running_pid = next_pid
                    self.processes[next_pid]["slices"] += 1
                    self.processes[next_pid]["last_run"] = time.time()
            else:
                self.running_pid = None

    def schedule_loop(self):
        while self.running:
            self._context_switch()
            time.sleep(self.quantum)

    def start(self):
        self.running = True
        self._thread = threading.Thread(target=self.schedule_loop, daemon=True)
        self._thread.start()
        print(f"[SCHEDULER] Preemptive Round-Robin started with {self.quantum*1000:.0f}ms quantum")

    def stop(self):
        self.running = False
        if self._thread:
            self._thread.join(timeout=1)
        print("[SCHEDULER] Scheduler stopped")

    def list(self) -> List[Dict[str, Any]]:
        with self._lock:
            out = []
            for pid, info in self.processes.items():
                out.append({
                    "pid": pid,
                    "state": info["state"],
                    "slices": info["slices"],
                    "last_run": info["last_run"]
                })
            return out

# Global
scheduler = Scheduler()
