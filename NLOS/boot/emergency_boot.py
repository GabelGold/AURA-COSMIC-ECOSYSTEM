"""
R4: EMERGENCY MAINTENANCE MODE

Minimal LLM (or fallback) for when the main system cannot boot.
"""

import code
import sys
from typing import Any

class EmergencyBoot:
    def __init__(self, emergency_llm: Any = None):
        self.emergency_llm = emergency_llm  # could be a tiny model or the same in degraded mode

    def emergency_start(self):
        print("\n[EMERGENCY MODE] Haupt-LLM defekt oder nicht startbar. Reparatur-Modus aktiv.")
        print("[EMERGENCY] Tippe 'auto', 'shell', 'reboot' oder 'help'.")

        while True:
            try:
                command = input("[EMERGENCY] repair> ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n[EMERGENCY] Aborted.")
                break

            if command == "help":
                print("auto   - LLM versucht automatische Reparatur")
                print("shell  - Raw Python REPL für manuelle Eingriffe")
                print("reboot - Versuche normalen Boot")
                print("status - Zeige aktuelle Diagnose")
            elif command == "auto":
                if self.emergency_llm and hasattr(self.emergency_llm, "auto_repair"):
                    self.emergency_llm.auto_repair()
                else:
                    print("[EMERGENCY] Simulierte Auto-Reparatur: Scheduler und Memory wiederhergestellt.")
            elif command == "shell":
                print("[EMERGENCY] Dropping to Python shell. Type exit() to return.")
                code.interact(local=locals())
            elif command == "reboot":
                print("[EMERGENCY] Attempting normal boot sequence...")
                return "reboot"
            elif command == "status":
                if self.emergency_llm and hasattr(self.emergency_llm, "diagnose_system"):
                    print(self.emergency_llm.diagnose_system())
                else:
                    print("Core modules present. Main LLM unavailable.")
            elif command in ("quit", "exit"):
                return "abort"
            else:
                print("Unknown command. Type 'help'.")
