# nova_pkg.ui

HTTP server and (planned) HTML templates.

| File | Status |
|------|--------|
| `server.py` | facade → `_NovaHTTPHandler` / `_ThreadingHTTPServer` |
| `templates/` | planned (dashboard, settings, diagnostics HTML) |

Endpoints remain defined in the monolith handler until Phase 6 cut-over.
