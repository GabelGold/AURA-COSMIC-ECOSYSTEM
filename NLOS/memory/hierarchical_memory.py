"""
MemGPT-inspired Hierarchical Memory for Natural Language OS.

- Working Memory (like RAM / context window): limited, fast, what the kernel LLM sees directly.
- Long-term Store (like disk): persistent facts, identity, history, experiences.
- "Interrupts": explicit signals that force the kernel to pay attention (user input, resource alerts, meta governance events).
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional

class HierarchicalMemory:
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

        self.working_memory: List[Dict[str, Any]] = []          # current "RAM" for the kernel
        self.long_term_path = self.base_dir / "long_term.jsonl" # append-only "disk"
        self.facts_path = self.base_dir / "facts.json"          # key-value persistent facts

        self.max_working_tokens_approx = 6000   # will be overridden by current mode
        self.current_tokens_approx = 0

    def load_facts(self) -> Dict[str, Any]:
        if self.facts_path.exists():
            return json.loads(self.facts_path.read_text(encoding="utf-8"))
        return {}

    def save_facts(self, facts: Dict[str, Any]):
        self.facts_path.write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")

    def append_long_term(self, entry: Dict[str, Any]):
        """Write to the 'disk' layer."""
        entry["ts"] = datetime.now().isoformat()
        with self.long_term_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def add_to_working(self, role: str, content: str, metadata: Optional[Dict] = None):
        """Add something to the current context window (RAM)."""
        item = {
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "ts": datetime.now().isoformat()
        }
        self.working_memory.append(item)
        # Very rough token estimate
        self.current_tokens_approx += len(content) // 4

    def get_working_context(self, max_items: int = 40) -> List[Dict[str, Any]]:
        """Return the slice the kernel LLM is allowed to see right now."""
        return self.working_memory[-max_items:]

    def summarize_and_offload(self, reason: str = "context_pressure"):
        """Classic MemGPT move: compress recent working memory into long-term + keep a short summary."""
        if not self.working_memory:
            return

        # Take the last N messages and turn them into a compact memory note
        recent = self.working_memory[-12:]
        summary_content = "OFFLOADED SUMMARY (" + reason + "):\n"
        for m in recent:
            summary_content += f"[{m['role']}] {m['content'][:300]}\n"

        self.append_long_term({
            "type": "memory_offload",
            "reason": reason,
            "summary": summary_content
        })

        # Keep only a very short tail + a note that something was offloaded
        self.working_memory = self.working_memory[-4:]
        self.working_memory.append({
            "role": "system",
            "content": f"[MEMORY] Context was compressed to long-term store. Reason: {reason}. Key summary available in long-term memory.",
            "metadata": {"offloaded": True}
        })
        self.current_tokens_approx = sum(len(m.get("content", "")) // 4 for m in self.working_memory)

    def interrupt(self, source: str, payload: Any):
        """Force the kernel's attention (like a hardware interrupt)."""
        self.add_to_working("interrupt", f"INTERRUPT from {source}: {payload}", {"interrupt": True, "source": source})

    def get_relevant_long_term(self, query: str, max_results: int = 5) -> List[str]:
        """Very simple retrieval for prototype. In real system this would be vector search."""
        if not self.long_term_path.exists():
            return []
        results = []
        with self.long_term_path.open("r", encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                    text = json.dumps(entry)
                    if any(word.lower() in text.lower() for word in query.split()[:5]):
                        results.append(text[:800])
                        if len(results) >= max_results:
                            break
                except:
                    pass
        return results

    # ===================== QUEUE MANAGER (Task B) =====================
    warning_threshold = 0.70   # 70% context -> warn the kernel
    flush_threshold   = 0.95   # 95% context -> auto flush oldest 20%

    def get_context_usage_ratio(self) -> float:
        """Approximate usage of the working 'RAM'."""
        if self.max_working_tokens_approx <= 0:
            return 0.0
        return min(1.0, self.current_tokens_approx / self.max_working_tokens_approx)

    def check_and_manage_queue(self) -> Dict[str, Any]:
        """Call this after every interaction. Returns what happened."""
        ratio = self.get_context_usage_ratio()
        action = "none"

        if ratio >= self.flush_threshold:
            self._flush_oldest_to_recursive_summary()
            action = "flushed"
        elif ratio >= self.warning_threshold:
            # Inject a system message so the kernel knows it is getting tight
            self.add_to_working(
                "system",
                "[QUEUE MANAGER] WARNING: Context usage at {:.1%} (threshold {}%). Consider offloading or being more concise.".format(
                    ratio, int(self.warning_threshold * 100)
                ),
                {"queue_warning": True}
            )
            action = "warned"

        return {
            "ratio": round(ratio, 3),
            "action": action,
            "current_tokens": self.current_tokens_approx,
            "max_tokens": self.max_working_tokens_approx
        }

    def _flush_oldest_to_recursive_summary(self):
        """Compress oldest ~20% of working memory into a recursive summary in long-term store."""
        if len(self.working_memory) < 8:
            return

        num_to_flush = max(4, len(self.working_memory) // 5)  # ~20%
        to_flush = self.working_memory[:num_to_flush]
        keep = self.working_memory[num_to_flush:]

        # Create recursive summary
        summary_lines = []
        for item in to_flush:
            summary_lines.append(f"[{item.get('role')}] {item.get('content','')[:400]}")

        summary_text = "RECURSIVE SUMMARY OF FLUSHED CONTEXT (oldest 20%):\n" + "\n".join(summary_lines)

        self.append_long_term({
            "type": "recursive_flush",
            "flushed_count": len(to_flush),
            "summary": summary_text[:3000]
        })

        # Replace flushed part with a compact marker
        marker = {
            "role": "system",
            "content": f"[QUEUE] Flushed {len(to_flush)} oldest messages to long-term recursive summary. Details in long-term store.",
            "metadata": {"flushed": True, "count": len(to_flush)}
        }

        self.working_memory = [marker] + keep
        self.current_tokens_approx = sum(len(m.get("content", "")) // 4 for m in self.working_memory)

    # ===================== KV-CACHE AS PROCESS STATE (Task C) =====================
    def checkpoint(self, checkpoint_id: str = None) -> str:
        """Save current working memory + facts + recall pointer as 'binary' (JSON for prototype)."""
        if checkpoint_id is None:
            checkpoint_id = f"ckpt-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

        ckpt_dir = self.base_dir / "checkpoints"
        ckpt_dir.mkdir(exist_ok=True)

        state = {
            "id": checkpoint_id,
            "ts": datetime.now().isoformat(),
            "working_memory": self.working_memory,
            "facts": self.load_facts(),
            "current_tokens": self.current_tokens_approx,
            "max_tokens": self.max_working_tokens_approx,
        }

        ckpt_path = ckpt_dir / f"{checkpoint_id}.json"
        ckpt_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

        self.append_long_term({"type": "checkpoint", "id": checkpoint_id})
        return checkpoint_id

    def restore(self, checkpoint_id: str) -> bool:
        ckpt_path = self.base_dir / "checkpoints" / f"{checkpoint_id}.json"
        if not ckpt_path.exists():
            return False

        state = json.loads(ckpt_path.read_text(encoding="utf-8"))
        self.working_memory = state.get("working_memory", [])
        facts = state.get("facts", {})
        self.save_facts(facts)
        self.current_tokens_approx = state.get("current_tokens", 0)
        self.max_working_tokens_approx = state.get("max_tokens", self.max_working_tokens_approx)

        self.append_long_term({"type": "restore", "id": checkpoint_id})
        return True

    def fork(self, new_id: str = None) -> str:
        """Copy-on-write style fork of current state."""
        if new_id is None:
            new_id = f"fork-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        # For prototype we just checkpoint the current state under new name
        # Real COW would share the underlying KV cache bytes until written.
        return self.checkpoint(new_id)
