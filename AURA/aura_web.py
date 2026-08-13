#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AURA status web UI — stdlib only. Default port 18794 (avoids live Nova 18791)."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "AURA") not in sys.path:
    sys.path.insert(0, str(ROOT / "AURA"))
if str(ROOT / "TOOLS") not in sys.path:
    sys.path.insert(0, str(ROOT / "TOOLS"))

from aura_core import status  # noqa: E402

PORT = 18794
HTML = """<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>AURA Status</title>
<style>
body{font-family:Segoe UI,sans-serif;background:#0f1419;color:#e7ecf1;margin:2rem}
h1{color:#7dd3fc} .ok{color:#4ade80} .bad{color:#f87171}
pre{background:#1b232c;padding:1rem;overflow:auto;border-radius:8px}
a{color:#7dd3fc}
</style></head><body>
<h1>AURA COSMIC ECOSYSTEM</h1>
<p>Read-only Status. Live-Nova bleibt auf Port 18791 unangetastet.</p>
<p><a href="/api/status">/api/status</a> · <a href="/api/health">/api/health</a></p>
<pre id="out">lade…</pre>
<script>
fetch('/api/status').then(r=>r.json()).then(j=>{
  const el=document.getElementById('out');
  el.textContent=JSON.stringify(j,null,2);
  el.className=j.healthy?'ok':'bad';
}).catch(e=>{document.getElementById('out').textContent=String(e)});
</script>
</body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/status":
            payload = status()
            self._send(200, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), "application/json")
            return
        if path == "/api/health":
            try:
                import live_check
                payload = live_check.collect()
            except Exception as exc:
                payload = {"ok": False, "error": str(exc)}
            self._send(200, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), "application/json")
            return
        self._send(404, b'{"error":"not found"}', "application/json")


def main() -> int:
    port = PORT
    if "--port" in sys.argv:
        i = sys.argv.index("--port")
        if i + 1 < len(sys.argv):
            port = int(sys.argv[i + 1])
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"AURA web: http://127.0.0.1:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("stop")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
