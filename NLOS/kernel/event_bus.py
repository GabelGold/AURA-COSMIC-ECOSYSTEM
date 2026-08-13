"""
H4: Real Event Bus (eBPF-like kernel events).

Processes can subscribe to events and get notified.
"""

from typing import Dict, List, Callable, Any
import threading

class EventBus:
    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self._lock = threading.Lock()
        self.event_log: List[Dict[str, Any]] = []

    def subscribe(self, event_type: str, handler: Callable[[Dict[str, Any]], None]):
        with self._lock:
            if event_type not in self.subscribers:
                self.subscribers[event_type] = []
            self.subscribers[event_type].append(handler)
        print(f"[EVENT_BUS] Subscribed to {event_type}")

    def publish(self, event_type: str, data: Dict[str, Any]):
        event = {
            "type": event_type,
            "data": data,
            "timestamp": __import__("time").time()
        }
        self.event_log.append(event)
        if len(self.event_log) > 1000:
            self.event_log = self.event_log[-500:]

        with self._lock:
            handlers = self.subscribers.get(event_type, [])[:]
        for h in handlers:
            try:
                h(event)
            except Exception as e:
                print(f"[EVENT_BUS] Handler error for {event_type}: {e}")

    def list_subscriptions(self) -> Dict[str, int]:
        with self._lock:
            return {k: len(v) for k, v in self.subscribers.items()}

    def get_recent(self, count: int = 10) -> List[Dict[str, Any]]:
        return self.event_log[-count:]

# Global
event_bus = EventBus()

# Convenience events
def publish_process_fork(child_pid: int, parent_pid: int):
    event_bus.publish("PROCESS_FORK", {"child_pid": child_pid, "parent_pid": parent_pid})

def publish_process_exit(pid: int, exit_code: int):
    event_bus.publish("PROCESS_EXIT", {"pid": pid, "exit_code": exit_code})

def publish_memory_pressure(usage: float):
    event_bus.publish("MEMORY_PRESSURE", {"usage": usage})
