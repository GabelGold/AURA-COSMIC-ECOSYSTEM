# nova_pkg — Modular NOVA Package

**Version:** 9.0.0-modular  
**Architecture:** Strangler Fig (monolith + incremental extraction)  
**Owner:** Christian Schmitt, Solingen

## Purpose

`nova_pkg` is the modular home of NOVA after the ultimate refactor.
The full former single-file implementation lives in `monolith.py` for
100% behavioral compatibility while core pieces move into focused modules.

## Layout

```
nova_pkg/
├── __init__.py          # public re-exports
├── app.py               # main/serve orchestration
├── monolith.py          # full former nova.py (SSOT until cut-over)
├── core/
│   ├── types.py         # CapResult, risk constants (extracted)
│   ├── config.py        # env/config helpers (extracted)
│   ├── tools_base.py    # CapabilityTool base (extracted)
│   ├── gate.py          # pure policy + ApprovalGate facade
│   ├── memory.py        # NovaMemory facade → monolith
│   └── backends.py      # LLM backends facade → monolith
├── features/
│   ├── versionguard.py  # FULL extract (scan/history/status)
│   ├── fs.py            # fs.* re-exports
│   ├── desktop.py / web.py / voice.py / vision.py
├── modules/             # Watchman, Council, Proactive, Dream facades
├── ui/server.py         # HTTP handler facade
└── bridge/              # MCP + Telegram facades
```

## Rules

1. **ApprovalGate stays central** — never bypass for HIGH/CRITICAL tools.
2. **stdlib-first** — no forced third-party deps.
3. **No circular imports** — `types` has no I/O; features do not import `ui`.
4. **When fully extracted**, monolith re-imports from the package (single source).

## Entry

```bash
python nova.py --serve
python -c "import nova; from nova_pkg.core.types import CapResult"
python tests/run_tests.py
```

## Module docs

| Package    | Responsibility                                      |
|-----------|------------------------------------------------------|
| `core`    | Memory, backends, tools base, gate, config           |
| `features`| User-facing tools (fs, desktop, web, voice, vision)  |
| `modules` | Background workers (watchman, council, dream, …)     |
| `ui`      | HTTP server + future templates                       |
| `bridge`  | MCP (Claude) + Telegram                              |

See `docs/REFACTORING_PLAN.md` for the full map and phases.
