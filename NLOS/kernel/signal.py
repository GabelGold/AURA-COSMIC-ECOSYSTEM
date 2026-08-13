"""
Simple signal system for NLOS processes.

Signals are delivered to registered handlers per process.
"""

from typing import Callable, Dict, Optional
import threading

class Signal:
    SIGTERM = 1  # Terminate
    SIGKILL = 2  # Force kill
    SIGSTOP = 3  # Pause
    SIGCONT = 4  # Continue

# Global signal handlers: pid -> {signal: handler}
_signal_handlers: Dict[int, Dict[int, Callable]] = {}
_signal_lock = threading.Lock()

def send_signal(pid: int, signal: int) -> bool:
    """Send signal to process. Returns True if delivered."""
    with _signal_lock:
        if pid not in _signal_handlers:
            return False
        handlers = _signal_handlers[pid]
        if signal in handlers:
            try:
                handlers[signal](pid, signal)
                return True
            except Exception:
                return False
        # Default actions for known signals
        if signal == Signal.SIGKILL:
            # Handled by process_manager.kill in higher layers
            return True
        if signal == Signal.SIGTERM:
            return True
        if signal in (Signal.SIGSTOP, Signal.SIGCONT):
            return True
        return False

def register_signal_handler(pid: int, signal: int, handler: Callable) -> None:
    """Register a handler for a specific process and signal."""
    with _signal_lock:
        if pid not in _signal_handlers:
            _signal_handlers[pid] = {}
        _signal_handlers[pid][signal] = handler

def unregister_pid(pid: int) -> None:
    """Clean up handlers when process dies."""
    with _signal_lock:
        _signal_handlers.pop(pid, None)

def get_handlers(pid: int) -> Dict[int, Callable]:
    with _signal_lock:
        return _signal_handlers.get(pid, {}).copy()
