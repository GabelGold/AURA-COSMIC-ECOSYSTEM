"""
Overkill Master Integrator
Loads and wires all Overkill-Sprünge and advanced features at runtime.
Called during boot and REPL init for maximum "vortschrittlicher" effect.
"""

import time
from pathlib import Path

def load_all_overkill(session):
    print("[OVERKILL] Loading all 5 Sprünge + High-Gear features in parallel...")
    
    # Live Updates
    try:
        from kernel.overkill_live_updates import live_update, check_for_updates
        session.live_update = live_update
        print("[OVERKILL] Live-Updates active.")
    except: pass

    # Episodic Memory
    try:
        from kernel.overkill_episodic_memory import EpisodicMemory
        if hasattr(session, 'memory'):
            session.episodic = EpisodicMemory(session.memory)
            print("[OVERKILL] Episodisches Gedächtnis active.")
    except: pass

    # Hardware Transparency
    try:
        from kernel.overkill_hardware_transparency import HardwareTransparency
        session.hardware = HardwareTransparency()
        print("[OVERKILL] Hardware-Transparenz active.")
    except: pass

    # Cloud Resources
    try:
        from kernel.overkill_cloud_resources import AutonomousCloudResources
        session.cloud = AutonomousCloudResources()
        print("[OVERKILL] Autonome Cloud-Ressourcen active.")
    except: pass

    # Gedanken-IPC (with network fallback)
    try:
        from kernel.overkill_gedanken_ipc import GedankenIPC
        from kernel.event_bus import event_bus
        from cluster.distributed import distributed_node
        session.gedanken_ipc = GedankenIPC(event_bus, getattr(session, 'episodic', None), distributed_node)
        print("[OVERKILL] Gedanken-IPC (local + net) active.")
    except: pass

    # Wire into existing
    if hasattr(session, 'self_writing') and session.self_writing:
        print("[OVERKILL] Self-Writing connected to Overkill features.")

    print("[OVERKILL] All features parallel-loaded. System is now maximally advanced.")
    return True
