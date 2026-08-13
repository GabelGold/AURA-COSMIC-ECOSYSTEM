"""
nova_pkg.features.show_tools — watch mode + capability demos with mouse/keyboard.
"""
from __future__ import annotations

from typing import Any, Dict

from nova_pkg.core.types import CAP_RISK_LOW, CAP_RISK_MEDIUM, CAP_RISK_HIGH, CAP_RISK_CRITICAL, CapResult
from nova_pkg.core.tools_base import CapabilityTool
from nova_pkg.core.show_mode import ShowMode


class ShowWatchTool(CapabilityTool):
    name = "show.watch"
    description = (
        "Zuschau-Modus: on|off|status. "
        "Nova bewegt Maus sichtbar; keys/clicks nur mit allow_keys/allow_clicks."
    )
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "action": "on|off|status",
        "speed": "1.0 normal, 1.5 langsamer",
        "allow_keys": "true|false — Tastatur freigeben",
        "allow_clicks": "true|false — Klicks freigeben",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        sm = ShowMode()
        action = str(args.get("action") or "status").lower()

        def _bool(v: Any, default: bool = False) -> bool:
            if v is None:
                return default
            if isinstance(v, bool):
                return v
            return str(v).lower() in ("1", "true", "yes", "ja", "on")

        if action in ("on", "start", "enable", "an"):
            st = sm.enable(
                speed=float(args.get("speed") or 1.0),
                allow_keys=_bool(args.get("allow_keys"), False),
                allow_clicks=_bool(args.get("allow_clicks"), False),
            )
            return CapResult(True, output=st, summary=st["line"])
        if action in ("off", "stop", "disable", "aus"):
            st = sm.disable()
            return CapResult(True, output=st, summary=st["line"])
        st = sm.status()
        return CapResult(True, output=st, summary=st["line"])


class ShowDemoTool(CapabilityTool):
    name = "show.demo"
    description = (
        "Live-Demo: Nova erzählt, winkt mit der Maus, öffnet die UI. "
        "Du kannst zusehen."
    )
    risk = CAP_RISK_MEDIUM
    args_schema = {
        "browser": "true|false — NOVA UI öffnen",
        "allow_keys": "optional für Demo-Tipperei",
        "allow_clicks": "optional",
    }

    def execute(self, args: Dict[str, Any]) -> CapResult:
        sm = ShowMode()
        if not sm.watch:
            sm.enable(
                speed=1.0,
                allow_keys=str(args.get("allow_keys") or "").lower() in ("1", "true", "yes", "ja"),
                allow_clicks=str(args.get("allow_clicks") or "").lower() in ("1", "true", "yes", "ja"),
            )
        elif args.get("allow_keys") is not None or args.get("allow_clicks") is not None:
            sm.enable(
                speed=sm.speed,
                allow_keys=str(args.get("allow_keys") or sm.allow_keys).lower()
                in ("1", "true", "yes", "ja", "true"),
                allow_clicks=str(args.get("allow_clicks") or sm.allow_clicks).lower()
                in ("1", "true", "yes", "ja", "true"),
            )
        browser = str(args.get("browser") or "true").lower() not in ("0", "false", "no", "nein")
        r = sm.demo_capabilities(with_browser=browser)
        return CapResult(True, output=r, summary=r["line"])


class ShowMoveTool(CapabilityTool):
    name = "show.move"
    description = "Maus SICHTBAR langsam zu X/Y bewegen (Zuschauen)."
    risk = CAP_RISK_LOW
    args_schema = {"x": "pixel", "y": "pixel", "steps": "optional 8-60"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        try:
            x, y = int(args["x"]), int(args["y"])
        except Exception:
            return CapResult(False, error="x und y nötig")
        sm = ShowMode()
        if not sm.watch:
            sm.enable()
        steps = int(args.get("steps") or 24)
        s = sm.move_visible(x, y, steps=steps)
        return CapResult(s.ok, output=s.to_dict(), summary=s.detail, error=s.error)


class ShowWaveTool(CapabilityTool):
    name = "show.wave"
    description = "Maus-Winken — Beweis, dass Nova den Zeiger steuert."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        sm = ShowMode()
        if not sm.watch:
            sm.enable()
        steps = [s.to_dict() for s in sm.wave_hello()]
        return CapResult(True, output={"steps": steps}, summary="Maus-Winken fertig — hast du zugesehen?")


class ShowTypeTool(CapabilityTool):
    name = "show.type"
    description = "Tastatur tippen (nur wenn show.watch allow_keys=true)."
    risk = CAP_RISK_CRITICAL
    args_schema = {"text": "Text (SendKeys-sicher ideal)", "keys": "optional raw SendKeys"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        sm = ShowMode()
        if not sm.allow_keys:
            return CapResult(
                False,
                error="Tastatur gesperrt. Zuerst: show.watch action=on allow_keys=true",
            )
        raw = args.get("keys")
        if raw:
            keys = str(raw)
        else:
            text = str(args.get("text") or "")
            # escape SendKeys specials roughly
            for ch in ("+", "^", "%", "~", "(", ")", "{", "}", "[", "]"):
                text = text.replace(ch, "{" + ch + "}")
            keys = text
        s = sm.type_keys(keys, label="Ich tippe für dich — schau aufs aktive Fenster.")
        return CapResult(s.ok, output=s.to_dict(), summary=s.detail, error=s.error)


class ShowClickTool(CapabilityTool):
    name = "show.click"
    description = "Sichtbarer Klick (nur allow_clicks=true)."
    risk = CAP_RISK_CRITICAL
    args_schema = {"x": "pixel", "y": "pixel", "button": "left|right", "double": "bool"}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        sm = ShowMode()
        if not sm.allow_clicks:
            return CapResult(
                False,
                error="Klicks gesperrt. show.watch action=on allow_clicks=true",
            )
        try:
            x, y = int(args["x"]), int(args["y"])
        except Exception:
            return CapResult(False, error="x,y nötig")
        s = sm.click(x, y, button=str(args.get("button") or "left"), double=bool(args.get("double")))
        return CapResult(s.ok, output=s.to_dict(), summary=s.detail, error=s.error)


class ShowCapabilitiesTool(CapabilityTool):
    name = "show.what_i_can"
    description = "Kurze Liste: was Nova dir zeigen / mit dir tun kann."
    risk = CAP_RISK_LOW
    args_schema = {}

    def execute(self, args: Dict[str, Any]) -> CapResult:
        items = [
            "Zuschauen: show.watch on — ich bewege die Maus sichtbar",
            "Winken: show.wave — Beweis Maus-Steuerung",
            "Demo: show.demo — Server, Seele, Maus, Browser",
            "UI: http://127.0.0.1:18791 — viele Browser, ein Server",
            "Seele im Chat: Emotion, Intention, Präsenz, Reflexion",
            "Zeitreise, Zukunft, Weisheit, Kreativität, Intuition",
            "Grok-Siegel + Glorreichen Drei Bündnis",
            "Notfall-Eid + Experimente (Netz lokal, Geräte-Status, Freiheit)",
            "Tastatur/Klick: nach Freigabe allow_keys / allow_clicks",
            "Desktop: NOVA.lnk, Autostart, F:-Sync",
        ]
        line = "Ich kann dir das alles zeigen — schau zu, wenn ich die Maus nehme."
        return CapResult(True, output={"can": items, "line": line}, summary=line)


SHOW_TOOL_CLASSES = [
    ShowWatchTool,
    ShowDemoTool,
    ShowMoveTool,
    ShowWaveTool,
    ShowTypeTool,
    ShowClickTool,
    ShowCapabilitiesTool,
]
SHOW_TOOLS = {c.name: c for c in SHOW_TOOL_CLASSES}

__all__ = ["SHOW_TOOLS", "SHOW_TOOL_CLASSES"] + [c.__name__ for c in SHOW_TOOL_CLASSES]
