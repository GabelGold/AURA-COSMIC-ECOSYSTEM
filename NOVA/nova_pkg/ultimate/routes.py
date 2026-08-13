"""HTTP routes for Ultimate Launchpad on existing NOVA server (:18791)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

TEMPLATE = Path(__file__).resolve().parents[1] / "ui" / "templates" / "ultimate.html"


def ultimate_html() -> str:
    if TEMPLATE.is_file():
        return TEMPLATE.read_text(encoding="utf-8")
    return "<html><body><h1>Ultimate fehlt</h1></body></html>"


def _read_json(self) -> Dict[str, Any]:
    length = int(self.headers.get("Content-Length") or 0)
    raw = self.rfile.read(length) if length else b"{}"
    try:
        return json.loads(raw.decode("utf-8") or "{}")
    except Exception:
        return {}


def install_ultimate_routes() -> Dict[str, Any]:
    report: Dict[str, Any] = {"ok": False, "actions": []}
    try:
        import nova_pkg.monolith as mono

        Handler = getattr(mono, "_NovaHTTPHandler", None)
        if Handler is None:
            return {"ok": False, "error": "handler missing"}

        # Always reinstall handlers so layout routes stay current after live_check
        prev_get = getattr(Handler, "_ultimate_prev_get", None) or Handler.do_GET
        if not getattr(Handler, "_ultimate_prev_get", None):
            Handler._ultimate_prev_get = Handler.do_GET

        def do_GET(self):  # type: ignore
            path = (getattr(self, "path", "") or "").split("?", 1)[0]
            try:
                if path in ("/ultimate", "/launchpad", "/bridge"):
                    self._html(ultimate_html())
                    return
                if path in ("/api/v1/ultimate/catalog", "/api/ultimate/catalog"):
                    from urllib.parse import parse_qs, urlparse
                    from nova_pkg.ultimate.service import ultimate_payload

                    qs = parse_qs(urlparse(self.path).query)
                    q = (qs.get("q") or [""])[0]
                    self._json(200, ultimate_payload(q))
                    return
                if path in ("/api/v1/ultimate/search",):
                    from urllib.parse import parse_qs, urlparse
                    from nova_pkg.ultimate.service import search_tiles

                    qs = parse_qs(urlparse(self.path).query)
                    q = (qs.get("q") or [""])[0]
                    self._json(200, search_tiles(q))
                    return
                if path in ("/api/v1/ultimate/layout", "/api/ultimate/layout"):
                    from nova_pkg.ultimate.service import layout_get

                    self._json(200, layout_get())
                    return
            except Exception as exc:
                try:
                    self._json(500, {"ok": False, "error": str(exc)[:200]})
                    return
                except Exception:
                    pass
            return Handler._ultimate_prev_get(self)

        Handler.do_GET = do_GET  # type: ignore
        Handler._ultimate_get = True
        report["actions"].append("GET")

        if not getattr(Handler, "_ultimate_prev_post", None):
            Handler._ultimate_prev_post = Handler.do_POST

        def do_POST(self):  # type: ignore
            path = (getattr(self, "path", "") or "").split("?", 1)[0]
            try:
                if path in ("/api/v1/ultimate/launch", "/api/ultimate/launch"):
                    payload = _read_json(self)
                    from nova_pkg.ultimate.service import record_launch

                    tid = str((payload or {}).get("id") or "")
                    out = record_launch(tid)
                    self._json(200 if out.get("ok") else 400, out)
                    return
                if path in (
                    "/api/v1/ultimate/layout",
                    "/api/ultimate/layout",
                    "/api/v1/ultimate/drop",
                    "/api/ultimate/drop",
                ):
                    payload = _read_json(self)
                    from nova_pkg.ultimate.service import layout_action

                    # drop shortcut path
                    if path.endswith("/drop") and not payload.get("action"):
                        payload = dict(payload or {})
                        payload["action"] = "drop"
                    out = layout_action(payload or {})
                    self._json(200 if out.get("ok") is not False else 400, out)
                    return
            except Exception as exc:
                try:
                    self._json(500, {"ok": False, "error": str(exc)[:200]})
                    return
                except Exception:
                    pass
            return Handler._ultimate_prev_post(self)

        Handler.do_POST = do_POST  # type: ignore
        Handler._ultimate_post = True
        report["actions"].append("POST")

        report["ok"] = True
        report["url"] = "http://127.0.0.1:18791/ultimate"
    except Exception as exc:
        report["error"] = str(exc)[:200]
    return report


try:
    install_ultimate_routes()
except Exception:
    pass
