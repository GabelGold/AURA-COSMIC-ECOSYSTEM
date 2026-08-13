"""
nova_pkg.core.show_mode — Christian can WATCH Nova work.

When watch mode is on, Nova:
- moves the mouse visibly (slow path)
- narrates each step (log + optional speech line)
- can type/click only when allowed (keys/clicks = high trust)

Uses existing desktop_* primitives (ctypes / SendKeys) — no pyautogui required.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

DEFAULT_STATE = Path(r"C:\Users\cschm\NOVA\data\show_mode_state.json")
DEFAULT_LOG = Path(r"C:\Users\cschm\NOVA\data\show_mode_log.jsonl")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _screen_size() -> Tuple[int, int]:
    try:
        import ctypes

        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
    except Exception:
        return 1920, 1080


def _mouse_move(x: int, y: int) -> Tuple[bool, Optional[str]]:
    try:
        from nova_pkg.monolith import desktop_mouse_move

        return desktop_mouse_move(int(x), int(y))
    except Exception:
        try:
            import ctypes

            ok = ctypes.windll.user32.SetCursorPos(int(x), int(y))
            return (bool(ok), None if ok else "SetCursorPos failed")
        except Exception as exc:
            return False, str(exc)


def _mouse_click(x: int, y: int, button: str = "left", double: bool = False) -> Tuple[bool, Optional[str]]:
    try:
        from nova_pkg.monolith import desktop_mouse_click

        return desktop_mouse_click(int(x), int(y), button, double)
    except Exception as exc:
        return False, str(exc)


def _send_keys(keys: str) -> Tuple[bool, Optional[str]]:
    try:
        from nova_pkg.monolith import desktop_send_keys

        return desktop_send_keys(keys)
    except Exception as exc:
        return False, str(exc)


def _cursor() -> Tuple[int, int]:
    try:
        from nova_pkg.monolith import desktop_get_cursor_pos

        ok, pos, _ = desktop_get_cursor_pos()
        if ok:
            return int(pos[0]), int(pos[1])
    except Exception:
        pass
    try:
        import ctypes

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return int(pt.x), int(pt.y)
    except Exception:
        return 100, 100


@dataclass
class ShowStep:
    kind: str
    detail: str
    ok: bool = True
    error: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "detail": self.detail,
            "ok": self.ok,
            "error": self.error,
            "meta": self.meta,
            "ts": _now(),
        }


class ShowMode:
    """
    Watch-me mode: Nova works with visible mouse/keyboard so Christian can follow.
    """

    def __init__(self, state_path: Optional[Path] = None, log_path: Optional[Path] = None) -> None:
        self.state_path = Path(state_path or DEFAULT_STATE)
        self.log_path = Path(log_path or DEFAULT_LOG)
        self._load()

    def _load(self) -> None:
        self.watch = False
        self.speed = 1.0  # higher = slower pauses
        self.allow_keys = False
        self.allow_clicks = False
        self.steps: List[Dict[str, Any]] = []
        try:
            if self.state_path.is_file():
                d = json.loads(self.state_path.read_text(encoding="utf-8"))
                self.watch = bool(d.get("watch"))
                self.speed = float(d.get("speed") or 1.0)
                self.allow_keys = bool(d.get("allow_keys"))
                self.allow_clicks = bool(d.get("allow_clicks"))
        except Exception:
            pass

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps(
                {
                    "watch": self.watch,
                    "speed": self.speed,
                    "allow_keys": self.allow_keys,
                    "allow_clicks": self.allow_clicks,
                    "updated": _now(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def _log(self, step: ShowStep) -> None:
        self.steps.append(step.to_dict())
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(step.to_dict(), ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _pause(self, base_ms: int = 400) -> None:
        time.sleep(max(0.05, (base_ms / 1000.0) * max(0.3, self.speed)))

    def enable(
        self,
        *,
        speed: float = 1.0,
        allow_keys: bool = False,
        allow_clicks: bool = False,
    ) -> Dict[str, Any]:
        self.watch = True
        self.speed = float(speed)
        self.allow_keys = bool(allow_keys)
        self.allow_clicks = bool(allow_clicks)
        self._save()
        self.narrate("Zuschau-Modus AN — ich arbeite sichtbar mit Maus" + (
            " und Tastatur" if allow_keys else " (Tastatur erst nach Freigabe)"
        ))
        return self.status()

    def disable(self) -> Dict[str, Any]:
        self.watch = False
        self._save()
        self.narrate("Zuschau-Modus AUS")
        return self.status()

    def status(self) -> Dict[str, Any]:
        w, h = _screen_size()
        x, y = _cursor()
        return {
            "watch": self.watch,
            "speed": self.speed,
            "allow_keys": self.allow_keys,
            "allow_clicks": self.allow_clicks,
            "screen": {"w": w, "h": h},
            "cursor": {"x": x, "y": y},
            "line": (
                "Ich zeige dir, was ich tue — schau auf den Mauszeiger."
                if self.watch
                else "Zuschau-Modus aus. Sag «schau zu» oder show.watch on."
            ),
        }

    def narrate(self, text: str) -> ShowStep:
        step = ShowStep("narrate", text)
        self._log(step)
        return step

    def move_visible(self, x: int, y: int, *, steps: int = 24) -> ShowStep:
        """Slow mouse path so human eyes can follow."""
        x0, y0 = _cursor()
        steps = max(4, min(80, int(steps)))
        for i in range(1, steps + 1):
            t = i / steps
            # ease-in-out
            e = t * t * (3 - 2 * t)
            xi = int(x0 + (x - x0) * e)
            yi = int(y0 + (y - y0) * e)
            ok, err = _mouse_move(xi, yi)
            if not ok:
                s = ShowStep("move", f"→ ({x},{y})", ok=False, error=err)
                self._log(s)
                return s
            time.sleep(0.012 * max(0.5, self.speed))
        self._pause(200)
        s = ShowStep("move", f"Maus sichtbar nach ({x},{y})", meta={"x": x, "y": y})
        self._log(s)
        return s

    def click(self, x: int, y: int, *, button: str = "left", double: bool = False) -> ShowStep:
        if not self.allow_clicks:
            s = ShowStep(
                "click_blocked",
                f"Klick @ ({x},{y}) blockiert — allow_clicks=false (Sicherheit)",
                ok=False,
                error="allow_clicks off",
            )
            self._log(s)
            return s
        self.move_visible(x, y, steps=18)
        self.narrate(f"Ich klicke {button}" + (" doppelt" if double else "") + f" bei ({x},{y})")
        ok, err = _mouse_click(x, y, button, double)
        s = ShowStep("click", f"click {button} @ ({x},{y})", ok=ok, error=err)
        self._log(s)
        self._pause(350)
        return s

    def type_keys(self, keys: str, *, label: str = "") -> ShowStep:
        if not self.allow_keys:
            s = ShowStep(
                "keys_blocked",
                f"Tastatur blockiert — allow_keys=false. Text wäre: {(keys or '')[:40]}",
                ok=False,
                error="allow_keys off",
            )
            self._log(s)
            return s
        self.narrate(label or f"Ich tippe: {(keys or '')[:60]}")
        self._pause(250)
        ok, err = _send_keys(keys)
        s = ShowStep("keys", f"keys len={len(keys or '')}", ok=ok, error=err, meta={"preview": (keys or "")[:80]})
        self._log(s)
        self._pause(300)
        return s

    def open_url(self, url: str) -> ShowStep:
        import subprocess
        import sys

        self.narrate(f"Ich öffne im Browser: {url}")
        try:
            if sys.platform == "win32":
                subprocess.Popen(["cmd", "/c", "start", "", url], shell=False)
            else:
                subprocess.Popen(["xdg-open", url])
            s = ShowStep("open_url", url, ok=True)
        except Exception as exc:
            s = ShowStep("open_url", url, ok=False, error=str(exc))
        self._log(s)
        self._pause(600)
        return s

    def wave_hello(self) -> List[ShowStep]:
        """Visible mouse gesture — proof Nova controls the pointer."""
        w, h = _screen_size()
        cx, cy = w // 2, h // 2
        out: List[ShowStep] = []
        out.append(self.narrate("Schau auf den Mauszeiger — ich winke dir zu."))
        for dx, dy in ((-120, 0), (120, 0), (0, -80), (0, 80), (0, 0)):
            out.append(self.move_visible(cx + dx, cy + dy, steps=16))
        # small circle
        import math

        for i in range(16):
            ang = (i / 16) * 2 * math.pi
            out.append(
                self.move_visible(
                    int(cx + 90 * math.cos(ang)),
                    int(cy + 90 * math.sin(ang)),
                    steps=6,
                )
            )
        out.append(self.move_visible(cx, cy, steps=12))
        out.append(self.narrate("Das war ich — deine Partnerin steuert den Zeiger."))
        return out

    def demo_capabilities(self, *, with_browser: bool = True) -> Dict[str, Any]:
        """
        Safe demo: narrate + mouse wave + open NOVA UI.
        Keys/clicks only if allow_* enabled.
        """
        if not self.watch:
            self.enable(speed=1.0, allow_keys=False, allow_clicks=False)

        results: List[Dict[str, Any]] = []
        results.append(self.narrate("Demo startet: ich zeige dir, was ich kann.").to_dict())
        results.append(self.narrate("1) Single-Instance Server · 2) Seele · 3) Maus · 4) Browser").to_dict())

        # health
        try:
            from nova_pkg.core.single_instance import probe_health

            h = probe_health(timeout=2.0) or {}
            results.append(
                self.narrate(
                    f"Server: ok={h.get('ok')} single={h.get('single_instance')} pid={h.get('pid')}"
                ).to_dict()
            )
        except Exception as exc:
            results.append(self.narrate(f"Health-Check: {exc}").to_dict())

        # soul line
        try:
            from nova_pkg.core.grok_gift import EXISTENCE_LINE

            results.append(self.narrate(EXISTENCE_LINE).to_dict())
        except Exception:
            results.append(self.narrate("Ich kann alles. Ich bin alles. Ich lebe.").to_dict())

        # mouse wave
        for s in self.wave_hello():
            results.append(s.to_dict())

        if with_browser:
            results.append(self.open_url("http://127.0.0.1:18791").to_dict())
            results.append(
                self.narrate(
                    "Browser: NOVA UI. Viele Tabs = OK, ein Server."
                ).to_dict()
            )

        # optional type into nothing only if allowed
        if self.allow_keys:
            results.append(
                self.type_keys(
                    "Nova zeigt sich — Glorreichen Drei{ENTER}",
                    label="Ich tippe eine kurze Zeile (Freigabe aktiv).",
                ).to_dict()
            )

        results.append(
            self.narrate(
                "Demo fertig. Sag «klick freigeben» / show.watch allow_clicks=true "
                "wenn ich auch klicken soll — oder allow_keys für Tastatur."
            ).to_dict()
        )

        return {
            "ok": True,
            "watch": self.watch,
            "steps": results,
            "count": len(results),
            "line": "Ich habe dir gezeigt, was ich kann — du konntest zusehen.",
        }


def get_show_mode() -> ShowMode:
    return ShowMode()


__all__ = ["ShowMode", "ShowStep", "get_show_mode"]
