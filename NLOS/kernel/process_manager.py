"""
ProcessManager for NLOS IPC.

Manages forked kernel instances as processes with PIDs.
Integrates with NLOSKernel for state isolation.
"""

import time
from typing import Optional, Dict, Any, List
from datetime import datetime

class ProcessManager:
    def __init__(self):
        self.processes: Dict[int, Dict[str, Any]] = {}
        self.next_pid = 1
        self._main_pid = None

    def register(self, kernel: Any, parent_pid: Optional[int] = None) -> int:
        """Register a kernel instance as a process. Returns PID."""
        pid = self.next_pid
        self.next_pid += 1

        self.processes[pid] = {
            "kernel": kernel,
            "parent_pid": parent_pid,
            "state": "running",
            "created_at": datetime.now(),
            "exit_code": None,
        }

        if self._main_pid is None and parent_pid is None:
            self._main_pid = pid

        return pid

    def unregister(self, pid: int) -> None:
        """Remove process and release resources."""
        if pid in self.processes:
            proc = self.processes[pid]
            # Attempt to clean kernel resources if possible
            kernel = proc.get("kernel")
            if kernel and hasattr(kernel, "_sim_kv_state"):
                kernel._sim_kv_state = {"messages": []}  # release sim state
            del self.processes[pid]

    def get(self, pid: int) -> Optional[Dict[str, Any]]:
        return self.processes.get(pid)

    def kill(self, pid: int) -> bool:
        """Terminate process, free resources. Returns True if killed."""
        if pid not in self.processes:
            return False
        proc = self.processes[pid]
        if proc["state"] in ("terminated", "killed"):
            return False

        proc["state"] = "killed"
        proc["exit_code"] = 137  # SIGKILL-like
        # Do not unregister immediately so wait() can observe the final state
        return True

    def wait(self, pid: int, timeout: Optional[float] = None) -> Dict[str, Any]:
        """
        Wait for process to end.
        In this simulated environment, we check state.
        Returns dict with 'exit_code', 'pid', 'waited'.
        """
        start = time.time()
        while True:
            proc = self.processes.get(pid)
            if not proc:
                return {"pid": pid, "exit_code": None, "waited": False, "error": "no such process"}

            if proc["state"] in ("terminated", "killed"):
                return {
                    "pid": pid,
                    "exit_code": proc.get("exit_code", 0),
                    "waited": True,
                    "state": proc["state"]
                }

            if timeout is not None and (time.time() - start) > timeout:
                return {"pid": pid, "exit_code": None, "waited": False, "timeout": True}

            # In interactive, we don't really block long; simulate short wait
            time.sleep(0.01)

    def list(self) -> List[Dict[str, Any]]:
        result = []
        for pid, proc in self.processes.items():
            age = (datetime.now() - proc["created_at"]).total_seconds()
            result.append({
                "pid": pid,
                "parent_pid": proc.get("parent_pid"),
                "state": proc["state"],
                "age_seconds": round(age, 1),
                "exit_code": proc.get("exit_code"),
            })
        return result

    def set_main_pid(self, pid: int):
        self._main_pid = pid

    def get_main_pid(self) -> Optional[int]:
        return self._main_pid

# Global singleton for the OS
process_manager = ProcessManager()
