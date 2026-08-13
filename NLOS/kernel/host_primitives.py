"""
Host Primitives — the narrow, auditable interface between the LLM Kernel and the "machine".

This is the spiritual equivalent of the 15 kernel-mediated host functions from the ProbeLogits/Anima research.
Everything the OS "does" to the outside world must go through one of these.

For the prototype we keep them in userspace but log them ruthlessly so the Meta layer can review.
Later these can become real syscalls or WASM host imports.
"""

from typing import Any, Dict, Callable, List, Optional
from datetime import datetime
import uuid
import json
from pathlib import Path

# IPC imports
from kernel.process_manager import process_manager
from kernel.ipc_pipe import create_pipe, IPCPipe
from kernel.signal import send_signal, register_signal_handler, Signal

# Global pipe registry: pipe_id -> (read_end, write_end)
_pipe_registry: Dict[str, tuple[IPCPipe, IPCPipe]] = {}
_next_pipe_id = 1

class HostPrimitives:
    def __init__(self, memory, meta_layer, log_fn=None, trace_dir: Path = None):
        self.memory = memory
        self.meta = meta_layer
        self.log_fn = log_fn or (lambda x: print("[HOST-PRIMITIVE]", x))
        self.call_log: List[Dict] = []
        self.traces: List[Dict] = []
        self.trace_dir = trace_dir or (Path(__file__).parent.parent / "observability")
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.trace_log_path = self.trace_dir / "traces.jsonl"
        self.max_traces_before_rotate = 10000

        self.primitives: Dict[str, Callable] = {
            "respond": self.respond,
            "read_persistent": self.read_persistent,
            "write_persistent_safe": self.write_persistent_safe,
            "log_event": self.log_event,
            "query_long_term": self.query_long_term,
            "set_mode": self.set_mode,
            "spawn_facet": self.spawn_facet,
            "send_message": self.send_message,
            "get_status": self.get_status,
            "offload_memory": self.offload_memory,
            "request_user_input": self.request_user_input,
            # IPC primitives (IPC-4)
            "process_kill": self.process_kill,
            "process_wait": self.process_wait,
            "pipe_write": self.pipe_write,
            "pipe_read": self.pipe_read,
            "signal_send": self.signal_send,
            "process_list": self.process_list,
        }

    def get_available_names(self, mode: str) -> list[str]:
        # In real system this would be filtered heavily by mode + meta policy
        base = list(self.primitives.keys())
        if mode == "minimal":
            return [p for p in base if p in ("respond", "read_persistent", "log_event", "get_status")]
        return base

    def call(self, name: str, args: Dict[str, Any], intent: str = "") -> Dict[str, Any]:
        if name not in self.primitives:
            return {"success": False, "error": f"Unknown primitive: {name}"}

        trace_id = str(uuid.uuid4())[:8]
        ts = datetime.now().isoformat()

        self.log_fn(f"PRIMITIVE CALL: {name} args={args}")
        self.call_log.append({"ts": ts, "name": name, "args": args})

        # Task F: AgentSight-style Intent-Action Trace
        trace_entry = {
            "trace_id": trace_id,
            "timestamp": ts,
            "intent": intent or "(no explicit reasoning provided to primitive)",
            "action": name,
            "args": args,
            "result": None,
            "success": None
        }

        try:
            result = self.primitives[name](**args)
            trace_entry["result"] = result
            trace_entry["success"] = True
            self.log_fn(f"PRIMITIVE RESULT: {name} -> {str(result)[:200]}")

            # Record trace
            self._record_trace(trace_entry)
            return {"success": True, "result": result, "trace_id": trace_id}
        except Exception as e:
            trace_entry["result"] = str(e)
            trace_entry["success"] = False
            self.log_fn(f"PRIMITIVE ERROR: {name} -> {e}")
            self._record_trace(trace_entry)
            return {"success": False, "error": str(e), "trace_id": trace_id}

    def _record_trace(self, entry: Dict[str, Any]):
        self.traces.append(entry)
        # Append to rotating log
        with self.trace_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        # Rotate
        if len(self.traces) > self.max_traces_before_rotate:
            self._rotate_traces()

    def _rotate_traces(self):
        backup = self.trace_log_path.with_suffix(f".{datetime.now().strftime('%Y%m%d-%H%M%S')}.jsonl")
        try:
            self.trace_log_path.rename(backup)
        except Exception:
            pass
        self.traces = self.traces[-1000:]  # keep recent in memory

    def get_trace(self, trace_id: str) -> Optional[Dict[str, Any]]:
        for t in reversed(self.traces):
            if t.get("trace_id") == trace_id:
                return t
        # fallback to disk
        if self.trace_log_path.exists():
            with self.trace_log_path.open("r", encoding="utf-8") as f:
                for line in reversed(f.readlines()):
                    try:
                        t = json.loads(line)
                        if t.get("trace_id") == trace_id:
                            return t
                    except:
                        pass
        return None

    # === Individual primitives ===

    def respond(self, message: str) -> str:
        # The kernel wants to speak to the user / external world
        return f"[OS] {message}"

    def read_persistent(self, key: str) -> Any:
        facts = self.memory.load_facts()
        return facts.get(key, None)

    def write_persistent_safe(self, key: str, value: Any, justification: str) -> str:
        # This is intentionally narrow. The kernel must supply a natural language justification.
        facts = self.memory.load_facts()
        facts[key] = {
            "value": value,
            "justification": justification,
            "ts": datetime.now().isoformat()
        }
        self.memory.save_facts(facts)
        self.memory.append_long_term({
            "type": "persistent_write",
            "key": key,
            "justification": justification
        })
        return f"Persistent fact '{key}' written. Justification recorded."

    def log_event(self, event: str, severity: str = "info") -> str:
        self.memory.append_long_term({"type": "kernel_event", "event": event, "severity": severity})
        return "Event logged."

    def query_long_term(self, query: str) -> list:
        return self.memory.get_relevant_long_term(query)

    def set_mode(self, new_mode: str, reason: str) -> str:
        # The kernel can propose a mode change. Meta layer should still review in full system.
        return f"Mode change to '{new_mode}' requested. Reason: {reason}. (Meta review required in full implementation)"

    def spawn_facet(self, facet_name: str, purpose: str) -> str:
        # In full system this would create a new cognitive agent with its own namespace
        return f"Request to spawn facet '{facet_name}' for: {purpose}. (Governed by Meta + Nova Resource Manager)"

    def send_message(self, to_namespace: str, content: str) -> str:
        return f"Message sent to {to_namespace}: {content[:120]}"

    def get_status(self) -> Dict[str, Any]:
        return {
            "working_memory_items": len(self.memory.working_memory),
            "approx_tokens": self.memory.current_tokens_approx,
            "long_term_entries": sum(1 for _ in open(self.memory.long_term_path)) if self.memory.long_term_path.exists() else 0,
            "last_primitive_calls": self.call_log[-5:]
        }

    def offload_memory(self, reason: str) -> str:
        self.memory.summarize_and_offload(reason)
        return "Memory offload triggered."

    def request_user_input(self, prompt: str) -> str:
        # In a real OS this would block until user provides input (interrupt style)
        return f"[BLOCKING] User input requested: {prompt}"

    # ===================== IPC Primitives (IPC-4) =====================

    def _get_or_create_pipe(self, pipe_id: str) -> Optional[tuple[IPCPipe, IPCPipe]]:
        global _pipe_registry, _next_pipe_id
        if pipe_id in _pipe_registry:
            return _pipe_registry[pipe_id]
        return None

    def process_kill(self, pid: int) -> bool:
        # Governance is handled at kernel level before calling primitive
        return process_manager.kill(pid)

    def process_wait(self, pid: int, timeout_ms: int = 0) -> Dict[str, Any]:
        timeout = timeout_ms / 1000.0 if timeout_ms > 0 else None
        return process_manager.wait(pid, timeout)

    def pipe_write(self, pipe_id: str, data: str) -> int:
        ends = self._get_or_create_pipe(pipe_id)
        if not ends:
            # Auto-create if not exists (for simplicity in CLI)
            read_end, write_end = create_pipe()
            global _pipe_registry, _next_pipe_id
            _pipe_registry[pipe_id] = (read_end, write_end)
            ends = _pipe_registry[pipe_id]
        write_end = ends[1]
        return write_end.write(data.encode("utf-8"))

    def pipe_read(self, pipe_id: str, size: int = 1024) -> str:
        ends = self._get_or_create_pipe(pipe_id)
        if not ends:
            return ""
        read_end = ends[0]
        data = read_end.read(size)
        return data.decode("utf-8", errors="replace")

    def signal_send(self, pid: int, signal: int) -> bool:
        return send_signal(pid, signal)

    def process_list(self) -> List[Dict[str, Any]]:
        return process_manager.list()
