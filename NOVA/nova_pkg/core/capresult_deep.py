"""
nova_pkg.core.capresult_deep — single CapResult source of truth.

Heals dual CapResult (monolith vs package) by forcing monolith.CapResult
to be nova_pkg.core.types.CapResult.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Type


def package_capresult() -> Type:
    from nova_pkg.core.types import CapResult

    return CapResult


def heal_monolith_capresult() -> Dict[str, Any]:
    """Rebind monolith.CapResult to package CapResult. Returns report."""
    P = package_capresult()
    report: Dict[str, Any] = {
        "ok": True,
        "package_id": id(P),
        "before_same": None,
        "after_same": None,
        "actions": [],
    }
    try:
        import nova_pkg.monolith as mono

        M = getattr(mono, "CapResult", None)
        report["before_same"] = M is P
        if M is not P:
            mono.CapResult = P
            report["actions"].append("rebound_monolith.CapResult")
        # also globals used by tools if main module is nova
        try:
            import sys

            for mod_name in ("nova", "__main__"):
                mod = sys.modules.get(mod_name)
                if mod is not None and hasattr(mod, "CapResult"):
                    if getattr(mod, "CapResult") is not P:
                        setattr(mod, "CapResult", P)
                        report["actions"].append(f"rebound_{mod_name}.CapResult")
        except Exception as exc:
            report["actions"].append(f"main_rebind_skip:{exc}")

        M2 = getattr(mono, "CapResult", None)
        report["after_same"] = M2 is P
        report["ok"] = M2 is P
        report["monolith_id"] = id(M2) if M2 else None
    except Exception as exc:
        report["ok"] = False
        report["error"] = str(exc)
    return report


def verify_identity() -> Dict[str, Any]:
    """Assert package CapResult is the only one tools should use."""
    P = package_capresult()
    out: Dict[str, Any] = {
        "package": f"{P.__module__}.{P.__name__}",
        "fields": list(getattr(P, "__dataclass_fields__", {}).keys()),
        "same_as_monolith": None,
        "ok": True,
    }
    try:
        from nova_pkg import monolith as m

        M = getattr(m, "CapResult", None)
        out["same_as_monolith"] = M is P
        if M is not P:
            out["ok"] = False
            out["hint"] = "call heal_monolith_capresult()"
    except Exception as exc:
        out["monolith_import"] = str(exc)[:120]
        # package alone is still valid
        out["ok"] = True
        out["same_as_monolith"] = None
    return out


def ensure_capresult_unity() -> Dict[str, Any]:
    """Heal then verify."""
    heal = heal_monolith_capresult()
    ver = verify_identity()
    return {
        "ok": bool(heal.get("ok") and ver.get("ok")),
        "heal": heal,
        "verify": ver,
        "source": "nova_pkg.core.types.CapResult",
        "doc": (
            "Alle Capabilities verwenden CapResult aus nova_pkg.core.types. "
            "Monolith re-exportiert dieselbe Klasse (kein Dual-Type)."
        ),
    }


# Auto-heal on import (safe, best-effort)
try:
    heal_monolith_capresult()
except Exception:
    pass


__all__ = [
    "package_capresult",
    "heal_monolith_capresult",
    "verify_identity",
    "ensure_capresult_unity",
]
