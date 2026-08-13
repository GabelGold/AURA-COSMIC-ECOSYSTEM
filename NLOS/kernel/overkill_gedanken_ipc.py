"""
Overkill-Sprung 5: Gedanken-IPC (Thought IPC)
Internal "thought" based inter-process / inter-agent communication.
Agents "think" messages that are routed via the kernel's episodic memory and event bus without traditional pipes/sockets.
"""

from typing import Dict, Any

class GedankenIPC:
    def __init__(self, event_bus, episodic_memory):
        self.event_bus = event_bus
        self.episodic = episodic_memory
        self.thought_log = []

    def send_thought(self, from_agent: str, to_agent: str, thought: str, context: Dict = None):
        msg = {
            "from": from_agent,
            "to": to_agent,
            "thought": thought,
            "context": context or {},
            "timestamp": str(__import__("datetime").datetime.now())
        }
        self.thought_log.append(msg)
        self.episodic.log_event(f"Thought from {from_agent} to {to_agent}", msg)
        self.event_bus.publish("GEDANKEN_IPC", msg)
        print(f"[GEDANKEN-IPC] {from_agent} → {to_agent}: {thought[:60]}...")

    def receive_thoughts(self, agent: str) -> list:
        return [m for m in self.thought_log if m["to"] == agent]
