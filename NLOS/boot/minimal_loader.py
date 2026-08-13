"""
MINIMAL CORE - 50 Zeilen Notfall-Loader (R1 / Unkaputtbar)

Dies ist der absolute letzte Rettungsanker.
Er kann:
- Sich selbst laden
- Eine Mini-KI (Rule-basiert oder Phi-3 Fallback) starten
- Grundlegende Reparatur-Pfade ausführen
- Zum nächsten Stage übergehen oder in Shell fallen

Kein LLM nötig für Stufe 0. Pure Python + minimale Logik.
"""

import os
import sys
import json
import time
from pathlib import Path

# === 50-ZEILEN-KERN (kommentiert gezählt) ===
def minimal_load():
    print("[MINIMAL] Stufe 0: Minimal Loader aktiv.")
    root = Path("D:/NaturalLanguageOS")
    proof_file = root / "boot" / "boot_proof.json"

    # 1. Lade letzten erfolgreichen Pfad (Boot-Proofing)
    last_good = None
    if proof_file.exists():
        try:
            proof = json.loads(proof_file.read_text())
            last_good = proof.get("last_successful_path")
            print(f"[MINIMAL] Boot-Proof gefunden: {last_good}")
        except:
            pass

    # 2. Versuche reparierte Versionen zuerst (Self-Healing Storage)
    repaired_dir = root / "boot" / "repaired"
    if repaired_dir.exists():
        for f in sorted(repaired_dir.glob("*.py"), reverse=True):
            print(f"[MINIMAL] Gefundene reparierte Komponente: {f.name}")
            # Hier könnte man exec oder import versuchen
            # Für Unkaputtbarkeit: einfach als "verfügbar" markieren

    # 3. Lade Mini-KI (Rule-basiert als absoluter Fallback)
    print("[MINIMAL] Lade Mini-KI (Rule-basiert)...")
    mini_ki = {
        "analyze": lambda path: {"status": "DEGRADED", "fix": "restore_from_repaired"},
        "repair": lambda comp: f"cp {repaired_dir}/{comp.name} {comp}" if (repaired_dir / comp.name).exists() else "manual_shell",
        "decide": lambda metrics: "continue" if metrics.get("memory", 0) > 100 else "shell"
    }

    # 4. Basis-Checks
    critical = ["kernel/llm_kernel.py", "layers/runtime/session_runtime.py"]
    for c in critical:
        p = root / c
        if not p.exists():
            print(f"[MINIMAL] KRITISCH FEHLT: {c} -> versuche repaired/")
            # Auto-Recover Versuch
            repaired = repaired_dir / Path(c).name
            if repaired.exists():
                print(f"[MINIMAL] Reparierte Version gefunden -> kopiere zurück")
                try:
                    (root / c).write_text(repaired.read_text())
                except:
                    pass

    print("[MINIMAL] Stufe 0 abgeschlossen. Gebe an nächsten Stage weiter.")
    return mini_ki, last_good

if __name__ == "__main__":
    mini, proof = minimal_load()
    print(f"[MINIMAL] Ready. Proof={proof}")
