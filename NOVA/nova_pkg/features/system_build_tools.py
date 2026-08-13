"""
nova_pkg.features.system_build_tools — F:\\NOVA_SYSTEM profile & build tools.
"""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CAP_RISK_MEDIUM, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.system_profile import SystemProfileService


class SystemBuildStatusTool(CapabilityTool):
    name = "system.build_status"
    description = "Status von F:\\NOVA_SYSTEM (Tree, Manifest, gespeichertes Profil)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        st = SystemProfileService().build_status()
        if not st.get("f_exists"):
            return CapResult(
                False,
                error="F:\\NOVA_SYSTEM fehlt — tools/Build-Nova-System-On-F.py ausführen",
                output=st,
            )
        tree = st.get("tree") or {}
        parts = [f"{k}:{v.get('files', 0)}" for k, v in tree.items()]
        return CapResult(
            True,
            output=st,
            summary="NOVA_SYSTEM ok · " + ", ".join(parts),
        )


class SystemProfileScanTool(CapabilityTool):
    name = "system.profile_scan"
    description = "Live Hardware/Software-Scan; optional speichern und Diff zum letzten Profil."
    risk = CAP_RISK_LOW
    args_schema = {"save": "1=speichern nach F: und data/", "diff": "1=mit letztem vergleichen"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        svc = SystemProfileService()
        live = svc.scan_live()
        out: Dict[str, Any] = {"live": live.to_dict(), "summary": live.summary_line()}
        if str(args.get("diff") or "1") in ("1", "true", "yes"):
            saved = svc.load_saved()
            if saved:
                out["diff"] = svc.diff(saved, live)
            else:
                out["diff"] = {"changed": True, "changes": ["kein gespeichertes Profil"]}
        written = []
        if str(args.get("save") or "") in ("1", "true", "yes"):
            written = svc.save(live)
            out["written"] = written
        return CapResult(
            True,
            output=out,
            summary=live.summary_line()
            + (
                f" · changes={len((out.get('diff') or {}).get('changes') or [])}"
                if out.get("diff")
                else ""
            ),
        )


class SystemProfileShowTool(CapabilityTool):
    name = "system.profile_show"
    description = "Gespeichertes Systemprofil anzeigen (F: oder data/)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        svc = SystemProfileService()
        p = svc.load_saved()
        if not p:
            return CapResult(False, error="kein Profil — system.profile_scan save=1")
        return CapResult(True, output=p.to_dict(), summary=p.summary_line())


class SystemOptimizeHintsTool(CapabilityTool):
    name = "system.optimize_hints"
    description = "Verdrahtungs- und Optimierungsentscheidungen (Architekt-Policy + Live)."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        hints = SystemProfileService().optimize_hints()
        lines = [f"{h['area']}: {h['action']} — {h['detail']}" for h in hints]
        return CapResult(True, output={"hints": hints}, summary="\n".join(lines)[:1200])


class SystemBuildRunTool(CapabilityTool):
    name = "system.build_run"
    description = (
        "Führt Build-Nova-System-On-F.py aus (erzeugt/aktualisiert F:\\NOVA_SYSTEM). "
        "MEDIUM: schreibt auf F:."
    )
    risk = CAP_RISK_MEDIUM
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        import subprocess
        import sys
        from pathlib import Path

        script = Path(r"C:\Users\cschm\NOVA\tools\Build-Nova-System-On-F.py")
        if not script.is_file():
            return CapResult(False, error="Build-Skript fehlt: " + str(script))
        try:
            r = subprocess.run(
                [sys.executable, str(script)],
                capture_output=True,
                text=True,
                timeout=600,
                encoding="utf-8",
                errors="replace",
            )
            ok = r.returncode == 0
            return CapResult(
                ok,
                output={
                    "returncode": r.returncode,
                    "stdout": (r.stdout or "")[-4000:],
                    "stderr": (r.stderr or "")[-2000:],
                },
                summary=("Build OK" if ok else "Build FAIL")
                + " · siehe F:\\NOVA_SYSTEM",
                error=None if ok else (r.stderr or "exit " + str(r.returncode)),
            )
        except Exception as exc:
            return CapResult(False, error=str(exc))


__all__ = [
    "SystemBuildStatusTool",
    "SystemProfileScanTool",
    "SystemProfileShowTool",
    "SystemOptimizeHintsTool",
    "SystemBuildRunTool",
]
