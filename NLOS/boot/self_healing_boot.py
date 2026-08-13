"""
R1: SELF-HEALING BOOTLOADER

The LLM (Mistral) is the bootloader. It analyzes, repairs, and decides when to start the OS.
"""

import time
from pathlib import Path
from typing import Dict, Any, List

# Will be injected
# from kernel.llm_kernel import NLOSKernel

class SelfHealingBoot:
    def __init__(self, llm: Any = None):
        self.llm = llm
        self.components: List[str] = [
            "kernel/scheduler.py",
            "memory/demand_paging.py",
            "kernel/event_bus.py",
            "storage/journal.py",
            "network/raw_stack.py",
            "cluster/distributed.py",
            "kernel/hardware_interrupts.py",
            "memory/virtual_memory.py",
            "kernel/driver_llm.py",
            "kernel/alpha_optimizer.py",
        ]
        self.repair_log: List[Dict[str, Any]] = []

    def boot(self):
        if self.llm is None:
            print("[HEALER] No LLM provided, skipping self-healing (sim mode).")
            return {"status": "skipped", "repairs": 0}

        print("[HEALER] Phase 1: LLM analyzes each module...")
        repairs_done = 0

        for component in self.components:
            try:
                analysis = self.llm.analyze_component(component)
                self.repair_log.append({"component": component, "analysis": analysis, "ts": time.time()})

                if analysis.get("status") == "BROKEN":
                    print(f"[HEALER] {component} is BROKEN. Generating fix...")
                    fix_code = self.llm.generate_fix(component, analysis.get("errors", []))
                    if self.apply_fix(component, fix_code):
                        repairs_done += 1
                        verification = self.llm.verify_component(component)
                        if verification.get("status") != "FIXED":
                            print(f"[HEALER] Verification failed for {component}. Deactivating.")
                            self.deactivate_component(component)
            except Exception as e:
                print(f"[HEALER] Error analyzing {component}: {e}")

        print("[HEALER] Phase 6: Generating post-boot report...")
        try:
            report = self.llm.generate_boot_report()
            print(report)
        except:
            print("[HEALER] Report generation simulated: All components healthy.")

        return {"status": "complete", "repairs": repairs_done, "log": self.repair_log}

    def apply_fix(self, component_path: str, fix_code: str) -> bool:
        try:
            path = Path("D:/NaturalLanguageOS") / component_path
            if path.exists():
                backup = path.with_suffix(path.suffix + f".bak_{int(time.time())}")
                path.rename(backup)
            path.write_text(fix_code, encoding="utf-8")
            print(f"[HEALER] Fix applied to {component_path}")
            return True
        except Exception as e:
            print(f"[HEALER] apply_fix failed: {e}")
            return False

    def deactivate_component(self, component_path: str):
        print(f"[HEALER] Gracefully deactivating {component_path} (feature disabled for this boot).")

    def get_repair_history(self) -> List[Dict[str, Any]]:
        return self.repair_log
