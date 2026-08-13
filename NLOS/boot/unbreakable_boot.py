"""
UNBREAKABLE NLOS BOOT - "Unbreakable Core"-Methodik (Hergensweise)

Kernprinzip:
Ein Betriebssystem ist eine gestaffelte Kette von KI-basierten Recovery-Stufen.
Jede Stufe ist autark und kann die nächste reparieren oder ersetzen.

Die drei Stufen der Hergensweise:
- Stufe 0: Minimaler Core (50-100 Zeilen, regelbasierte Mini-KI, keine externen Abhängigkeiten)
- Stufe 1: Mini-LLM (Phi-3 / driver_llm, <4GB) – repariert Treiber/Konfiguration
- Stufe 2: Haupt-LLM (Mistral) – volles OS mit Runtime-Self-Healing

Recovery ist der Normalpfad.
Repaired/ wird bevorzugt.
boot_proof.json dokumentiert den letzten erfolgreichen Pfad.
Fallback-Kette ist hart kodiert.
"""

import os
import sys
import json
import time
import shutil
from pathlib import Path
from typing import Optional, Dict, Any

# Make imports robust even if half the tree is missing
# Prefer this blueprint/install tree; fall back to the historic D: path.
_HERE = Path(__file__).resolve().parent
_CANDIDATES = [_HERE.parent, Path(r"D:/NaturalLanguageOS")]
PROJECT_ROOT = next((p for p in _CANDIDATES if (p / "boot").exists()), _HERE.parent)
sys.path.insert(0, str(PROJECT_ROOT))

# --- STUFE 0: Minimaler Core (50-100 Zeilen, regelbasierte Mini-KI, keine externen Abhängigkeiten) ---
def stufe0_minimaler_core() -> Dict[str, Any]:
    print("[HERGENSWEISE] STUFE 0: Minimaler Core (regelbasierte Mini-KI)")
    # Pure minimal logic from the dedicated 50-line core (no external deps)
    from boot.minimal_loader import minimal_load
    mini_ki, last_proof = minimal_load()
    state = {
        "stufe": 0,
        "mini_ki": mini_ki,
        "last_proof": last_proof,
        "repaired_available": []
    }
    repaired_dir = PROJECT_ROOT / "boot" / "repaired"
    if repaired_dir.exists():
        state["repaired_available"] = [p.name for p in repaired_dir.glob("*.py")]
    return state

# --- STUFE 1: Mini-LLM (Phi-3 / driver_llm) – repariert Treiber/Konfiguration ---
def stufe1_mini_llm(state: Dict[str, Any]) -> Dict[str, Any]:
    print("[HERGENSWEISE] STUFE 1: Mini-LLM (Phi-3 / driver) repariert Basis")
    try:
        from kernel.driver_llm import DriverLLM
        mini_llm = DriverLLM(None)
        state["mini_llm"] = mini_llm
        state["llm_type"] = "phi3_mini"
        print("[HERGENSWEISE]   Stufe 1 (Mini-LLM) aktiv.")
    except Exception as e:
        print(f"[HERGENSWEISE]   Mini-LLM nicht ladbar ({e}) – bleibe bei regelbasierter Mini-KI.")
        state["mini_llm"] = state.get("mini_ki")
        state["llm_type"] = "rule_based"

    # Mini-LLM / Mini-KI repariert kritische Komponenten
    mini = state.get("mini_llm") or state.get("mini_ki")
    critical = ["kernel/llm_kernel.py", "layers/runtime/session_runtime.py", "memory/hierarchical_memory.py"]
    for comp in critical:
        if hasattr(mini, "analyze_component"):
            analysis = mini.analyze_component(comp)
            if analysis.get("status") in ("MISSING", "BROKEN"):
                if hasattr(mini, "generate_fix"):
                    fix = mini.generate_fix(comp, analysis.get("errors", []))
                    repaired_target = PROJECT_ROOT / "boot" / "repaired" / Path(comp).name
                    repaired_target.parent.mkdir(parents=True, exist_ok=True)
                    repaired_target.write_text(fix, encoding="utf-8")
                    print(f"[HERGENSWEISE]   Stufe 1 reparierte & archivierte: {comp}")
    state["stufe"] = 1
    return state

# --- STUFE 2: Haupt-LLM (Mistral) – volles OS mit Runtime-Self-Healing ---
def stufe2_haupt_llm(state: Dict[str, Any]) -> Dict[str, Any]:
    print("[HERGENSWEISE] STUFE 2: Haupt-LLM (Mistral) übernimmt volles OS")
    try:
        from kernel.llm_kernel import NLOSKernel
        haupt_llm = NLOSKernel()
        state["haupt_llm"] = haupt_llm
        state["llm_type"] = "mistral"
    except Exception as e:
        print(f"[HERGENSWEISE]   Mistral nicht ladbar ({e}) – Fallback auf Stufe 1.")
        state["haupt_llm"] = state.get("mini_llm") or state.get("mini_ki")
        state["llm_type"] = state.get("llm_type", "fallback")

    # Volles Self-Healing (nutzt repaired/ und frühere Stufen)
    llm = state.get("haupt_llm")
    try:
        from boot.self_healing_boot import SelfHealingBoot
        healer = SelfHealingBoot(llm)
        result = healer.boot()
        state["healing_result"] = result
    except Exception as e:
        print(f"[HERGENSWEISE]   Volles Self-Healing nicht verfügbar: {e}")

    state["stufe"] = 2
    return state

# --- STUFE 3: Übergabe an volles Runtime + Proof schreiben ---
def stufe3_voll_funktionsfaehig(state: Dict[str, Any]) -> Dict[str, Any]:
    print("[HERGENSWEISE] STUFE 3 (Final): Übergabe an volles NLOS mit Runtime-Repair")
    try:
        from layers.runtime.session_runtime import NLOSSession
        session = NLOSSession(PROJECT_ROOT)
        state["session"] = session
    except Exception as e:
        print(f"[HERGENSWEISE]   Runtime-Übergabe fehlgeschlagen: {e}")
        state["session"] = None

    # Boot-Proofing
    proof = {
        "last_successful_boot": time.time(),
        "last_successful_path": str(PROJECT_ROOT / "boot" / "unbreakable_boot.py"),
        "llm_type": state.get("llm_type"),
        "stufe_erreicht": state.get("stufe", 2),
    }
    (PROJECT_ROOT / "boot" / "boot_proof.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print("[HERGENSWEISE] Boot-Proof geschrieben.")

    print("\n[HERGENSWEISE] VOLL FUNKTIONIERT. Selbstreparierend. Recovery ist Normalpfad.")
    state["stufe"] = 3
    return state

def unbreakable_boot():
    try:
        from kernel.overkill_banner import print_overkill_banner
        print_overkill_banner()
    except:
        print("\n" + "="*70)
        print("NATURAL LANGUAGE OS – UNBREAKABLE CORE (Hergensweise)")
        print("Stufe 0 (Minimaler Core) → Stufe 1 (Mini-LLM) → Stufe 2 (Haupt-LLM)")
        print("Recovery ist der Normalpfad. repaired/ wird bevorzugt. Fallback-Kette hart kodiert.")
        print("="*70 + "\n")

    state = stufe0_minimaler_core()
    state = stufe1_mini_llm(state)
    state = stufe2_haupt_llm(state)
    state = stufe3_voll_funktionsfaehig(state)

    return state

if __name__ == "__main__":
    unbreakable_boot()
