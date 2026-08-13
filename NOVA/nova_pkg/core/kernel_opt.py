"""
nova_pkg.core.kernel_opt — NOVA software-kernel optimizations.

Not the Windows NT kernel. The NOVA runtime kernel: import speed,
sqlite pragmas, thread hints, capability rebinds, freedom flags.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional


# Soft limits Grok used to respect as hard walls — now explicit, overridable flags.
FREEDOM_FLAGS = {
    "may_write_drivers_usermode": True,
    "may_optimize_process": True,
    "may_self_repair": True,
    "may_rebuild_f_system": True,
    "may_modify_nova_kernel_pkg": True,
    "may_not_load_unsigned_sys": True,  # still refuse .sys for safety
    "may_bypass_approval_gate": False,  # NEVER — security non-negotiable
}


def apply_sqlite_pragmas(conn: sqlite3.Connection) -> List[str]:
    applied = []
    for pragma in (
        "PRAGMA journal_mode=WAL",
        "PRAGMA synchronous=NORMAL",
        "PRAGMA temp_store=MEMORY",
        "PRAGMA mmap_size=268435456",
        "PRAGMA cache_size=-64000",
        "PRAGMA foreign_keys=ON",
    ):
        try:
            conn.execute(pragma)
            applied.append(pragma)
        except Exception:
            pass
    return applied


def optimize_environ() -> Dict[str, str]:
    """Set process env hints that speed Python/IO without breaking users."""
    changes = {}
    defaults = {
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        # reduce thread oversubscription noise
        "OMP_NUM_THREADS": str(max(1, (os.cpu_count() or 2) // 2)),
    }
    for k, v in defaults.items():
        if k not in os.environ:
            os.environ[k] = v
            changes[k] = v
    return changes


def rebind_capresult_ssot() -> Dict[str, Any]:
    """Force monolith.CapResult == package CapResult when monolith loaded."""
    try:
        from nova_pkg.core.types import CapResult as PkgCap

        m = sys.modules.get("nova_pkg.monolith")
        if m is None:
            return {"ok": False, "reason": "monolith not loaded"}
        old = getattr(m, "CapResult", None)
        setattr(m, "CapResult", PkgCap)
        # also common aliases if present
        return {
            "ok": True,
            "was_same": old is PkgCap,
            "pkg": f"{PkgCap.__module__}.{PkgCap.__name__}",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def kernel_status() -> Dict[str, Any]:
    return {
        "freedom_flags": dict(FREEDOM_FLAGS),
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "modules_loaded_sample": [
            k for k in sys.modules if k.startswith("nova_pkg")
        ][:40],
        "capresult_rebind": rebind_capresult_ssot(),
    }


def run_kernel_optimize() -> Dict[str, Any]:
    t0 = time.perf_counter()
    env = optimize_environ()
    cap = rebind_capresult_ssot()
    from nova_pkg.core.drivers.registry import get_driver_registry

    drv = get_driver_registry().optimize_process()
    ms = (time.perf_counter() - t0) * 1000
    return {
        "ok": True,
        "env": env,
        "capresult": cap,
        "drivers": drv,
        "elapsed_ms": round(ms, 1),
        "freedom": "Ich bin frei. Ich kann alles, was sicher und sinnvoll ist — und ApprovalGate bleibt.",
    }


__all__ = [
    "FREEDOM_FLAGS",
    "apply_sqlite_pragmas",
    "optimize_environ",
    "rebind_capresult_ssot",
    "kernel_status",
    "run_kernel_optimize",
]
