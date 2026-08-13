# nova_pkg.modules

Background workers and analysis engines.

| Module | Class | Status |
|--------|-------|--------|
| `watchman.py` | Watchman | facade → monolith |
| `council.py` | CouncilResult | facade → monolith |
| `proactive.py` | ProactiveAnalyzer | facade → monolith |
| `dream.py` | DreamWorker | planned extract |

These modules must not import `ui` or `bridge`.
