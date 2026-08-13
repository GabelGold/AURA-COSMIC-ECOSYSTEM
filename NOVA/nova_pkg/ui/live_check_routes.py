"""Install /live_check and /api/v1/live_check (+ ui_version) on monolith handler."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

TEMPLATE = Path(__file__).resolve().parent / "templates" / "live_check.html"


def live_check_html() -> str:
    if TEMPLATE.is_file():
        return TEMPLATE.read_text(encoding="utf-8")
    return "<html><body><h1>Live-Check fehlt</h1></body></html>"


def install_live_check_routes() -> Dict[str, Any]:
    report: Dict[str, Any] = {"ok": False, "actions": []}
    try:
        import nova_pkg.monolith as mono

        Handler = getattr(mono, "_NovaHTTPHandler", None)
        if Handler is None:
            return {"ok": False, "error": "no handler"}

        # wrap do_GET
        if not getattr(Handler, "_live_get_wrapped", False):
            orig_get = getattr(Handler, "_help_orig_do_GET", None) or Handler.do_GET

            def do_GET(self):  # type: ignore
                path = (getattr(self, "path", "") or "").split("?", 1)[0]
                try:
                    if path in ("/live_check", "/live-check", "/frisch"):
                        self._html(live_check_html())
                        return
                    if path in ("/api/ui_version", "/api/v1/ui_version"):
                        from nova_pkg.core.live_check import get_ui_version, status

                        mem = getattr(self, "memory", None)
                        st = status(mem)
                        self._json(
                            200,
                            {
                                "version": st.get("ui_version") or get_ui_version(),
                                "pid": st.get("pid"),
                                "ok": True,
                            },
                        )
                        return
                except Exception as exc:
                    try:
                        self._json(500, {"ok": False, "error": str(exc)[:200]})
                        return
                    except Exception:
                        pass
                return orig_get(self)

            Handler.do_GET = do_GET  # type: ignore
            Handler._live_get_wrapped = True
            report["actions"].append("do_GET")

        # wrap do_POST
        if not getattr(Handler, "_live_post_wrapped", False):
            orig_post = Handler.do_POST

            def do_POST(self):  # type: ignore
                path = (getattr(self, "path", "") or "").split("?", 1)[0]
                try:
                    if path in (
                        "/api/v1/live_check",
                        "/api/live_check",
                        "/api/clear_cache",
                        "/api/reload_ui",
                        "/api/restart",
                    ):
                        length = int(self.headers.get("Content-Length") or 0)
                        raw = self.rfile.read(length) if length > 0 else b"{}"
                        try:
                            payload = json.loads(raw.decode("utf-8") or "{}")
                        except Exception:
                            payload = {}
                        if not isinstance(payload, dict):
                            payload = {}

                        from nova_pkg.core import live_check as lc

                        mem = getattr(self, "memory", None)
                        if path.endswith("clear_cache"):
                            action = "cache"
                        elif path.endswith("reload_ui"):
                            action = "ui"
                        elif path.endswith("restart"):
                            action = "restart"
                        else:
                            action = str(payload.get("action") or "status")

                        restart = bool(payload.get("restart"))
                        if action == "full" and payload.get("restart") is False:
                            restart = False
                        elif action == "full":
                            # default full without hard kill unless requested
                            restart = bool(payload.get("restart"))

                        out = lc.run_action(
                            action,
                            mem,
                            tool=str(payload.get("tool") or ""),
                            scope=str(payload.get("scope") or "*"),
                            restart=restart,
                        )
                        self._json(
                            200,
                            {
                                "ok": out.get("ok", True) if isinstance(out, dict) else True,
                                "output": out,
                                "line": out.get("line") if isinstance(out, dict) else "",
                            },
                        )
                        return
                except Exception as exc:
                    try:
                        self._json(500, {"ok": False, "error": str(exc)[:240]})
                        return
                    except Exception:
                        pass
                return orig_post(self)

            Handler.do_POST = do_POST  # type: ignore
            Handler._live_post_wrapped = True
            report["actions"].append("do_POST")

        # Cache-Control: HTML no-cache when serving via _html
        if not getattr(mono, "_live_html_nocache", False):
            orig_html = getattr(Handler, "_html", None)
            if orig_html:

                def _html(self, body: str, status: int = 200):  # type: ignore
                    # inject version meta
                    try:
                        from nova_pkg.core.live_check import get_ui_version

                        ver = get_ui_version()
                        if isinstance(body, str) and "</head>" in body and "nova-ui-version" not in body:
                            body = body.replace(
                                "</head>",
                                f'<meta name="nova-ui-version" content="{ver}">\n'
                                f'<script>window.__NOVA_UI_VERSION__="{ver}";</script>\n</head>',
                                1,
                            )
                    except Exception:
                        pass
                    return orig_html(self, body, status)

                Handler._html = _html  # type: ignore
                mono._live_html_nocache = True
                report["actions"].append("html_version_meta")

        report["ok"] = True
    except Exception as exc:
        report["error"] = str(exc)[:200]
    return report


try:
    install_live_check_routes()
except Exception:
    pass
