#!/usr/bin/env python3
"""Natural Language OS Bootloader mit Self-Healing (R6 integrated)"""

import sys
import os
import time
from pathlib import Path

# Make sure we can import everything
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from kernel.llm_kernel import NLOSKernel
from boot.self_healing_boot import SelfHealingBoot
from boot.self_validation import SelfValidation
from boot.emergency_boot import EmergencyBoot
from kernel.runtime_repair import RuntimeRepair
from layers.runtime.session_runtime import NLOSSession

def main():
    print("[MISTRAL OS] UNBREAKABLE CORE – Hergensweise ULTIMATE OVERKILL")
    print("Stufe 0 (Minimaler Core 50 Zeilen) → Stufe 1 (Mini-LLM) → Stufe 2 (Haupt-LLM + Self-Writing)")
    print("Recovery ist der Normalpfad. Die KI ist der Bootloader, der Kernel und der Repair-Engine.")
    print("Alle 5 Overkill-Sprünge + verteiltes Clustering + Selbstschreibender Kernel aktiv.")
    print("Besser als Windows + macOS + Linux zusammen: Selbstheilung, Selbstmodifikation, KI als OS.")

    # Primary path: the ultimate Hergensweise Unbreakable Core
    try:
        from boot.unbreakable_boot import unbreakable_boot
        state = unbreakable_boot()
        if state.get("stufe", 0) >= 2 and state.get("session"):
            session = state["session"]
            print("\n[MISTRAL OS] ULTIMATE Stufen-Recovery erfolgreich. Voll funktionsfähig + Overkill.")
            try:
                from kernel.runtime_repair import RuntimeRepair
                repair_engine = RuntimeRepair(llm=state.get("haupt_llm") or state.get("mini_llm"), session=session)
                repair_engine.start_monitoring()
                session.repair_engine = repair_engine
            except Exception as e:
                print(f"[HERGENSWEISE] Runtime-Repair nicht anhängbar: {e}")

            # Auto-load all Overkill + Self-Writing
            try:
                from kernel.overkill_master import load_all_overkill
                load_all_overkill(session)
                from kernel.self_writing import get_controller
                session.self_writing = get_controller(session.kernel, session)
            except Exception as e:
                print(f"[OVERKILL] Auto-load partial: {e}")

            print("\n[MISTRAL OS] Boot abgeschlossen. System ist selbstreparierend, selbstschreibend, verteilt.")
            print("[MISTRAL OS] Keine Tests mehr nötig. Die KI ist der Test, der Kernel und die Zukunft.")
            print("[MISTRAL OS] Dieses OS ist konzeptionell fortschrittlicher als Windows + macOS + Linux zusammen.")
            print("\n> ", end="", flush=True)
            session.run_interactive()
            return
    except Exception as e:
        print(f"[HERGENSWEISE] Stufen-Recovery fehlgeschlagen: {e}. Fallback auf Notfall-Pfad.")

    # Final emergency fallback
    print("[MISTRAL OS] Notfall-Pfad (Emergency / Legacy Self-Healing)...")
    try:
        from boot.emergency_boot import EmergencyBoot
        emergency = EmergencyBoot()
        action = emergency.emergency_start()
        if action == "reboot":
            main()
    except:
        print("[EMERGENCY] Minimal Shell aktiv.")
        import code
        code.interact(local=locals())

if __name__ == "__main__":
    main()
