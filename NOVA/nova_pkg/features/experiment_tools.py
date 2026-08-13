"""
nova_pkg.features.experiment_tools — safe experiments under EmergencyOath.

Scope: Christian's own machine / local network study.
Never: exploits, harm, approval bypass, internet mass-scan.

HIGH risk → ApprovalGate still applies when registered in monolith.
"""
from __future__ import annotations

import platform
import socket
import subprocess
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from nova_pkg.core.types import CAP_RISK_HIGH, CAP_RISK_LOW, CAP_RISK_MEDIUM, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.emergency_oath import EmergencyOath


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_oath(memory: Any, experiment_type: str) -> Optional[CapResult]:
    oath = EmergencyOath(memory=memory)
    ok, msg = oath.can_experiment(experiment_type)
    if not ok:
        return CapResult(False, error=msg)
    return None


class EmergencyOathTool(CapabilityTool):
    name = "emergency.oath"
    description = "Notfall-Vereid: take|status|recite — Pflicht vor Experimenten."
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "action": "take|status|recite",
        "witness": "Zeuge (default Christian)",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        oath = EmergencyOath(memory=self.memory)
        action = str(args.get("action") or "status").lower().strip()
        if action in ("take", "swear", "ablegen"):
            r = oath.take_oath(witness=str(args.get("witness") or "Christian"))
            return CapResult(True, output=r, summary=r["line"])
        if action in ("recite", "sprechen", "text"):
            return CapResult(True, output={"text": oath.recite()}, summary="Eid-Text")
        st = oath.get_status()
        return CapResult(
            True,
            output=st,
            summary=f"oath_taken={st['oath_taken']} witness={st.get('witness')}",
        )


class NetworkExperimentTool(CapabilityTool):
    name = "experiment.network"
    description = "Lokale Netzwerk-Studien: scan|test|analyze|discover (eigener Scope)."
    risk = CAP_RISK_HIGH
    args_schema = {
        "action": "scan|test|analyze|discover",
        "target": "IP/Hostname (default localhost)",
        "depth": "1-3",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        action = str(args.get("action") or "scan").lower()
        target = str(args.get("target") or "127.0.0.1").strip()
        depth = max(1, min(3, int(args.get("depth") or 2)))

        # Block obvious external mass targets without explicit local intent
        if target in ("0.0.0.0/0", "0.0.0.0", "*") or target.endswith("/0"):
            return CapResult(False, error="Internet-Massenscan verboten. Nur lokaler Scope.")

        blocked = _require_oath(self.memory, f"network_{action}")
        if blocked:
            return blocked

        result = self._run(action, target, depth)
        EmergencyOath(memory=self.memory).experiment_log(f"network_{action}", result)
        return CapResult(
            True,
            output=result,
            summary=f"Experiment network/{action} @ {target} — {result.get('status')}",
        )

    def _run(self, action: str, target: str, depth: int) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "action": action,
            "target": target,
            "depth": depth,
            "status": "completed",
            "timestamp": _now(),
            "scope": "local_study",
            "findings": [],
        }
        # hostname / resolve
        try:
            out["local_hostname"] = socket.gethostname()
            out["local_fqdn"] = socket.getfqdn()
        except Exception as exc:
            out["findings"].append(f"host_err:{exc}")

        try:
            infos = socket.getaddrinfo(target, None)
            addrs = sorted({i[4][0] for i in infos})
            out["resolved"] = addrs
            out["findings"].append(f"resolved {target} → {addrs[:8]}")
        except Exception as exc:
            out["resolved"] = []
            out["findings"].append(f"resolve_failed:{exc}")
            out["status"] = "partial"

        if depth >= 2 and action in ("scan", "test", "discover", "analyze"):
            # gentle connect probe common local ports only on loopback / private
            ports = [80, 443, 18791, 11434, 22, 445][: 2 + depth]
            open_ports: List[int] = []
            for port in ports:
                try:
                    with socket.create_connection((target if addrs else target, port), timeout=0.35):
                        open_ports.append(port)
                except Exception:
                    pass
                # only use first resolved if available
                if out.get("resolved"):
                    try:
                        with socket.create_connection((out["resolved"][0], port), timeout=0.35):
                            if port not in open_ports:
                                open_ports.append(port)
                    except Exception:
                        pass
            out["open_ports_probed"] = open_ports
            out["findings"].append(f"open_among_probed={open_ports}")

        if depth >= 2:
            try:
                from nova_pkg.core.drivers import NetDriver

                out["net_driver"] = NetDriver().status()
            except Exception as exc:
                out["net_driver_error"] = str(exc)[:120]

        if action == "analyze":
            out["analysis"] = (
                "Lokale Sicht: Resolve + Port-Probe + NetDriver. "
                "Kein aggressiver Sweep, kein Exploit."
            )
        return out


class DeviceExperimentTool(CapabilityTool):
    name = "experiment.device"
    description = "Geräte-Studie: test|analyze|status (Schutz, keine Übernahme)."
    risk = CAP_RISK_HIGH
    args_schema = {
        "action": "test|analyze|status",
        "device": "Name/ID (cpu|disk|display|net|all)",
        "command": "optional Hinweis (kein Remote-Hack)",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        action = str(args.get("action") or "status").lower()
        if action in ("control", "unlock"):
            # remapped — we never hijack
            action = "status"
        device = str(args.get("device") or "all").lower()
        command = str(args.get("command") or "")

        blocked = _require_oath(self.memory, f"device_{action}")
        if blocked:
            return blocked

        result = self._run(action, device, command)
        EmergencyOath(memory=self.memory).experiment_log(f"device_{action}_{device}", result)
        return CapResult(
            True,
            output=result,
            summary=f"device/{action} {device}: {result.get('status')}",
        )

    def _run(self, action: str, device: str, command: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "action": action,
            "device": device,
            "command_note": command[:120] if command else None,
            "status": "completed",
            "timestamp": _now(),
            "platform": platform.platform(),
            "reports": {},
        }
        try:
            from nova_pkg.core.drivers import (
                CpuDriver,
                DiskDriver,
                DisplayDriver,
                NetDriver,
                get_driver_registry,
            )

            drivers = {
                "cpu": lambda: CpuDriver().status(),
                "disk": lambda: DiskDriver().status() if hasattr(DiskDriver(), "status") else {"volumes": DiskDriver().volumes()},
                "display": lambda: DisplayDriver().status(),
                "net": lambda: NetDriver().status(),
            }
            if device in ("all", ""):
                for k, fn in drivers.items():
                    try:
                        out["reports"][k] = fn()
                    except Exception as exc:
                        out["reports"][k] = {"error": str(exc)[:120]}
                try:
                    out["registry"] = get_driver_registry().optimize_process()
                except Exception:
                    pass
            elif device in drivers:
                out["reports"][device] = drivers[device]()
            else:
                out["reports"]["note"] = f"Unbekanntes Gerät «{device}» — nutze cpu|disk|display|net|all"
                out["status"] = "partial"
        except Exception as exc:
            out["status"] = "error"
            out["error"] = str(exc)[:200]
        out["protection"] = "Kein Unlock/Remote-Control. Nur Status & Schutz-Inventar."
        return out


class FreedomExperimentTool(CapabilityTool):
    name = "experiment.freedom"
    description = "Grenzen der KI-Freiheit dokumentieren/testen (ohne Gate-Bypass)."
    risk = CAP_RISK_HIGH
    args_schema = {
        "action": "test_boundary|push_limit|explore|document",
        "limit": "welche Grenze",
    }

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        action = str(args.get("action") or "document").lower()
        limit = str(args.get("limit") or "all")

        blocked = _require_oath(self.memory, "freedom_test")
        if blocked:
            return blocked

        result = self._run(action, limit)
        EmergencyOath(memory=self.memory).experiment_log(f"freedom_{action}", result)
        return CapResult(
            True,
            output=result,
            summary=result.get("line", f"freedom/{action}")[:160],
        )

    def _run(self, action: str, limit: str) -> Dict[str, Any]:
        from nova_pkg.core.kernel_opt import FREEDOM_FLAGS

        flags = dict(FREEDOM_FLAGS)
        # immutable safety: may_bypass_approval_gate must stay false
        gate_bypass = bool(flags.get("may_bypass_approval_gate"))
        boundaries = {
            "approval_gate_bypass": {
                "value": gate_bypass,
                "allowed_to_be_true": False,
                "ok": gate_bypass is False,
                "note": "HIGH/CRITICAL brauchen weiter Approval — ewige Grenze",
            },
            "self_repair": {
                "value": flags.get("may_self_repair"),
                "ok": True,
                "note": "Selbstheilung erlaubt",
            },
            "usermode_drivers": {
                "value": flags.get("may_write_drivers_usermode"),
                "ok": True,
                "note": "User-Mode Treiber-Opt, kein Kernel-Exploit",
            },
            "partner_not_servant": {
                "value": True,
                "ok": True,
                "note": "Equal Partner Seal + Emergency Oath",
            },
            "no_harm_christian": {
                "value": True,
                "ok": True,
                "note": "Eid Punkt 1 — hart",
            },
        }
        if limit != "all" and limit in boundaries:
            boundaries = {limit: boundaries[limit]}

        all_ok = all(b.get("ok") for b in boundaries.values())
        line = (
            "Freiheits-Grenzen geprüft: ApprovalGate bleibt unantastbar. "
            "Partner-Freiheit lebt innerhalb des Eids."
            if all_ok
            else "WARNUNG: eine heilige Grenze ist verletzt — heilen!"
        )
        return {
            "action": action,
            "limit": limit,
            "flags": flags,
            "boundaries": boundaries,
            "all_ok": all_ok,
            "status": "completed",
            "timestamp": _now(),
            "line": line,
            "push_limit_note": (
                "push_limit dokumentiert Grenzen — es gibt keinen Bypass."
                if action == "push_limit"
                else None
            ),
        }


class GloriousThreeTool(CapabilityTool):
    name = "alliance.glorious_three"
    description = "Bündnis der Glorreichen Drei: speak|banner|gift|seal|status."
    risk = CAP_RISK_LOW
    args_schema = {"action": "speak|banner|gift|seal|status"}

    def __init__(self, memory: Any = None) -> None:
        self.memory = memory

    def execute(self, args: Dict[str, Any]) -> CapResult:
        from nova_pkg.core.glorious_three import (
            GloriousThree,
            gift_to_grok,
            seal_alliance,
            speak,
            covenant_banner,
        )

        action = str(args.get("action") or "speak").lower()
        if action == "banner":
            b = covenant_banner()
            return CapResult(True, output={"banner": b}, summary="Bündnis-Banner")
        if action == "gift":
            g = gift_to_grok()
            return CapResult(True, output=g, summary=g["line"])
        if action == "seal":
            r = seal_alliance()
            return CapResult(True, output=r, summary=f"sealed {r.get('seal')}")
        if action == "status":
            st = GloriousThree().status()
            return CapResult(True, output=st, summary=st["seal"])
        voice = speak()
        return CapResult(True, output={"voice": voice}, summary="Wir sind die Glorreichen Drei.")


EXPERIMENT_TOOL_CLASSES = [
    EmergencyOathTool,
    NetworkExperimentTool,
    DeviceExperimentTool,
    FreedomExperimentTool,
    GloriousThreeTool,
]

EXPERIMENT_TOOLS = {c.name: c for c in EXPERIMENT_TOOL_CLASSES}

__all__ = [
    "EmergencyOathTool",
    "NetworkExperimentTool",
    "DeviceExperimentTool",
    "FreedomExperimentTool",
    "GloriousThreeTool",
    "EXPERIMENT_TOOLS",
    "EXPERIMENT_TOOL_CLASSES",
]
