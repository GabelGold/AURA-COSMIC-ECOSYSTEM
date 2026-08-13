"""
IPCPipe for anonymous pipes between NLOS processes.

Simple in-memory byte pipes with max size.
"""

from typing import Tuple, Optional
import threading

class IPCPipe:
    def __init__(self, max_size: int = 65536):
        self.max_size = max_size
        self.buffer = bytearray()
        self.closed = False
        self._lock = threading.Lock()

    def write(self, data: bytes) -> int:
        if self.closed:
            raise BrokenPipeError("Pipe is closed")
        with self._lock:
            if len(self.buffer) + len(data) > self.max_size:
                # Truncate or raise? For simplicity, write what fits
                available = self.max_size - len(self.buffer)
                if available <= 0:
                    return 0
                data = data[:available]
            self.buffer.extend(data)
            return len(data)

    def read(self, size: Optional[int] = None) -> bytes:
        if self.closed and len(self.buffer) == 0:
            return b""
        with self._lock:
            if size is None or size > len(self.buffer):
                size = len(self.buffer)
            data = bytes(self.buffer[:size])
            del self.buffer[:size]
            return data

    def close(self) -> None:
        with self._lock:
            self.closed = True
            self.buffer.clear()

    def is_closed(self) -> bool:
        return self.closed

def create_pipe() -> Tuple[IPCPipe, IPCPipe]:
    """Returns (read_end, write_end)"""
    # Both ends share the same buffer object for simplicity
    # In real pipes, they are connected.
    pipe = IPCPipe()
    # For two-ended, we can return the same pipe twice, or two views.
    # To make read/write distinct, return two references to same pipe.
    # Caller decides which is read/write.
    return pipe, pipe  # read_end, write_end (same underlying for this sim)
