# NOVA Ultimate Refactoring Plan

**Architect:** Grok (Lead)  
**Owner:** Christian Schmitt, Solingen  
**Date:** 2026-08-02  
**Source:** `nova.py` ≈ **88 612 lines / ~4.2 MB** (not 18k — monolit is larger)

---

## 1. Reality & Strategy

### 1.1 Constraint honesty
- A single-session perfect split into ≤400-line files for **every** tool is impossible without multi-day CI.
- **Strategy chosen:** **Strangler Fig**
  1. Move monolith into package as `nova_pkg/monolith.py` (zero behavior change).
  2. Extract **core** modules with real code + re-exports.
  3. Features/modules/ui/bridge start as **facades** re-exporting from monolith, then get filled.
  4. Thin `nova.py` entry (~100 lines) for CLI/`--serve`/imports.
  5. stdlib tests for extracted core.

### 1.2 Non-negotiables preserved
- ApprovalGate central for HIGH/CRITICAL
- stdlib-first (no forced pytest install)
- Portable memory (SQLite)
- Chat + pattern-router + capabilities API

---

## 2. Target layout

```
C:\Users\cschm\NOVA\
├── nova.py                      # Entry only (thin)
├── nova_pkg/
│   ├── __init__.py              # Public re-exports
│   ├── monolith.py              # Full former nova.py (compat core)
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py            # env + config helpers
│   │   ├── types.py             # CapResult, risk constants, Turn DTO
│   │   ├── memory.py            # NovaMemory (+ schema helpers)
│   │   ├── backends.py          # Backend hierarchy + select_backend
│   │   ├── tools_base.py        # CapabilityTool, Registry API
│   │   └── gate.py              # ApprovalGate (+ audit hooks)
│   ├── features/
│   │   ├── __init__.py
│   │   ├── fs.py                # re-export / later extract fs.*
│   │   ├── desktop.py
│   │   ├── web.py
│   │   ├── voice.py
│   │   ├── vision.py
│   │   └── versionguard.py      # native VersionGuard tools (extracted)
│   ├── modules/
│   │   ├── __init__.py
│   │   ├── watchman.py
│   │   ├── council.py
│   │   ├── dream.py
│   │   └── proactive.py
│   ├── ui/
│   │   ├── __init__.py
│   │   └── server.py            # HTTP handler re-export / extract
│   ├── bridge/
│   │   ├── __init__.py
│   │   ├── mcp.py
│   │   └── telegram.py
│   └── app.py                   # serve/chat/main orchestration
├── tests/
│   ├── test_memory_core.py
│   ├── test_types.py
│   ├── test_versionguard.py
│   └── run_tests.py             # stdlib unittest runner
└── docs/
    └── REFACTORING_PLAN.md      # this file
```

---

## 3. Symbol → module map (primary)

| Symbol / Section | Approx lines | Target |
|------------------|-------------:|--------|
| Turn, NovaMemory | 1796–6740 | `core/memory.py` |
| Backend, Offline, Ollama, …, select_backend | 7195–9500 | `core/backends.py` |
| CapResult, CAP_RISK_* | 13941–13990 | `core/types.py` |
| CapabilityTool + fs/shell base | 14277–15600 | `core/tools_base.py` + features/* |
| CapabilityRegistry | 53953–54300 | `core/tools_base.py` |
| ApprovalGate | 54699–55200 | `core/gate.py` |
| Watchman | 13550–13940 | `modules/watchman.py` |
| ProactiveAnalyzer | 11919–12670 | `modules/proactive.py` |
| Council | 9129–9510 | `modules/council.py` |
| VersionGuard* | 51351–51845 | `features/versionguard.py` |
| _NovaHTTPHandler | 81506–87070 | `ui/server.py` |
| pattern_intent_router, grounded_chat | 58137–62700 | stay monolith until chat package |
| HTML templates | 64810–81500 | `ui/templates/` (later) |
| main / ENTRY | 88343+ | `app.py` |

---

## 4. Dependency graph

```
types ──► tools_base ──► gate
  │            │
  ▼            ▼
memory ◄────── features/* (tools need memory + CapResult)
  │
  ▼
backends ◄─── modules/council, chat (grounded_chat)
  │
  ▼
app / ui.server / monolith (wiring)
```

**Rule:** No feature imports `ui`. No bridge imports `features` except via registry.

---

## 5. Phases (execution)

| Phase | Deliverable | Status |
|------|-------------|--------|
| P0 | Plan + backup | **done** |
| P1 | Package + monolith move + thin entry | **done** |
| P2 | Extract types, versionguard, config | **done** |
| P3 | Extract memory/backends/gate facades + pure gate policy | **done** |
| P4 | stdlib tests (`tests/run_tests.py`) | **done** |
| P5 | Extract 50 tools into features/* (fs/desktop/web/…) | **done** |
| P6 | HTML → ui/templates/ (26 files) + load_template | **done** |
| P7 | Monolith rebinds tool classes from features | **done** |
| P8 | Extract nova/skill/ki/ha/icloud/telegram (+ rebind) | **done** (~195 classes) |
| P9 | NovaMemory + Backends → core/ | planned |
| P10 | HTTP-Server → ui/server.py | planned |
| P11 | Monolith → ~200-line re-export shell | planned |
| note | `os.*` tools: not present as capability `name=os.*` in current monolith (0 matches) | — |

---

## 6. Compatibility contract

External scripts that do `from nova import NovaMemory` or `import nova` **must keep working**.

- `nova.py` re-exports public API from `nova_pkg`.
- `nova_pkg.monolith` holds full implementation until each piece is fully cut over.
- When a module is fully extracted, monolith does:
  `from nova_pkg.core.memory import NovaMemory  # single source`

---

## 7. Test plan (stdlib)

```text
python tests/run_tests.py
```

- `test_types.py` — CapResult.to_dict
- `test_versionguard.py` — baseline + real diff
- `test_memory_core.py` — add_turn / get_config if DB available
- No pytest required

---

## 8. Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Circular imports | types first; lazy imports in app |
| 88k-line cut errors | keep monolith as SSOT until tests green |
| Production serve break | smoke: `python -c "import nova"` + health |
| Line-count 400 limit | enforced for **new** modules; large extractions get further split tickets |

---

## 9. Decision log (architect)

1. **Package name `nova_pkg`** — avoids shadowing `nova.py` entry on `sys.path`.
2. **Strangler over big-bang** — Christian’s live system must not die mid-refactor.
3. **VersionGuard lives in `features/versionguard.py`** — already native tools; first clean extract.
4. **ApprovalGate not weakened** — gate stays CRITICAL path.
5. **400-line rule** = target for new files; document exceptions for transitional extracts.

---

*Next: implement package + thin entry + first real extracts + tests.*
