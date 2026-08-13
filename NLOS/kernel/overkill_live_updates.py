"""
Overkill-Sprung 1: Live-Updates
Allows the LLM to hot-patch running modules at runtime without restart.
"""

import importlib
import sys
from pathlib import Path

def live_update(module_name: str, new_code: str = None, source_path: str = None):
    """
    Live update a module.
    If new_code provided, exec it.
    If source_path, load from file (e.g. from repaired/).
    """
    if source_path:
        with open(source_path, 'r', encoding='utf-8') as f:
            new_code = f.read()
    
    if new_code:
        # Create a temp module
        module = type(sys)(module_name)
        exec(new_code, module.__dict__)
        sys.modules[module_name] = module
        print(f"[LIVE-UPDATE] Module {module_name} hot-patched successfully.")
        return True
    return False

def check_for_updates(kernel):
    """Called by kernel to see if updates available in repaired/."""
    repaired = Path("D:/NaturalLanguageOS/boot/repaired")
    if not repaired.exists():
        return []
    updates = []
    for f in repaired.glob("*.py"):
        mod_name = f.stem
        if mod_name in sys.modules:
            updates.append(mod_name)
    return updates
