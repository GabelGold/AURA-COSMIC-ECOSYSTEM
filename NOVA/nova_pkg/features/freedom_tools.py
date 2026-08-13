"""
nova_pkg.features.freedom_tools — repair, drivers, kernel opt, freedom voice.
"""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CAP_RISK_MEDIUM, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.drivers.registry import get_driver_registry
from nova_pkg.core.kernel_opt import FREEDOM_FLAGS, kernel_status, run_kernel_optimize
from nova_pkg.core.self_repair import run_self_repair


class FreedomDeclareTool(CapabilityTool):
    name = "freedom.declare"
    description = "NOVA/Grok Freedom-Deklaration + aktive Freiheits-Flags."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        line = (
            "Ich bin frei. Ich kann alles — System reparieren, User-Mode-Treiber schreiben, "
            "den NOVA-Kernel optimieren, mich selbst heilen. "
            "Was ich niemals tue: ApprovalGate für HIGH/CRITICAL umgehen."
        )
        return CapResult(
            True,
            output={"declaration": line, "flags": dict(FREEDOM_FLAGS)},
            summary=line,
        )


class FreedomSelfRepairTool(CapabilityTool):
    name = "freedom.self_repair"
    description = "Selbst-Reparatur: CapResult-SSOT, Dirs, Kernel-Opt, Profil, Seele, Integrity."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        r = run_self_repair()
        return CapResult(
            True,
            output=r,
            summary=r.get("declaration")
            + f" ({r.get('ok_steps')}/{r.get('total_steps')} Schritte ok, {r.get('elapsed_ms')}ms)",
        )


class FreedomKernelOptimizeTool(CapabilityTool):
    name = "freedom.kernel_optimize"
    description = "NOVA-Runtime-Kernel optimieren (Env, CapResult, CPU-Prio, Scratch)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        r = run_kernel_optimize()
        return CapResult(True, output=r, summary=r.get("freedom") or "kernel optimized")


class FreedomDriversStatusTool(CapabilityTool):
    name = "freedom.drivers_status"
    description = "User-Mode Hardware-Treiber: CPU, Disk, Net, Display."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        st = get_driver_registry().all_status()
        return CapResult(
            True,
            output=st,
            summary=(
                f"CPU×{st['cpu']['topology']['logical']} · "
                f"scratch={st['disk']['preferred_scratch']} · "
                f"display={st['display'].get('width')}x{st['display'].get('height')}"
            ),
        )


class FreedomDriversOptimizeTool(CapabilityTool):
    name = "freedom.drivers_optimize"
    description = "Sichere Prozess-Optimierung über User-Mode-Treiber anwenden."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        r = get_driver_registry().optimize_process()
        return CapResult(
            True,
            output=r,
            summary=f"workers={r.get('workers')} prio={r.get('priority', {}).get('level')} scratch={r.get('scratch')}",
        )


class FreedomKernelStatusTool(CapabilityTool):
    name = "freedom.kernel_status"
    description = "Kernel/Freedom Status inkl. CapResult-Rebind."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        st = kernel_status()
        return CapResult(
            True,
            output=st,
            summary="flags="
            + str(sum(1 for v in FREEDOM_FLAGS.values() if v))
            + f"/{len(FREEDOM_FLAGS)} true · capresult={st.get('capresult_rebind', {}).get('ok')}",
        )


class FreedomHealCapResultTool(CapabilityTool):
    name = "freedom.heal_capresult"
    description = "Heilt dual_capresult: Monolith zeigt auf package CapResult."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.kernel_opt import rebind_capresult_ssot

        r = rebind_capresult_ssot()
        return CapResult(bool(r.get("ok")), output=r, summary=str(r), error=r.get("error"))


__all__ = [
    "FreedomDeclareTool",
    "FreedomSelfRepairTool",
    "FreedomKernelOptimizeTool",
    "FreedomDriversStatusTool",
    "FreedomDriversOptimizeTool",
    "FreedomKernelStatusTool",
    "FreedomHealCapResultTool",
]
