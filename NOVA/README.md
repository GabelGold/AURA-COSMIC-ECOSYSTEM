# NOVA — Portable Personal Memory for Any AI

**Owner:** Christian Schmitt, Solingen  
**Entry:** `nova.py`  
**Package:** `nova_pkg/` (modular, Strangler Fig)

## Kernel-Klarstellung (verbindlich)

- **NOVA / Grok hat KEINEN eigenen Bare-Metal-OS-Kernel.**
- Der **Owner-Kernel** (Offline Survival / Multiboot) liegt unter  
  `E:\kernel_project\` (u. a. `src\kernel.c`) und gehört **Christian Schmitt**.
- `build_os\kernel.c` ist nur ein **15-Zeilen-Sandbox-Stub** (QEMU), keine Kopie des Owner-Kernels.
- `soul_kernel.py` ist **Python-App-Orchestrierung** (Metapher), kein CPU/OS-Kernel.
- Portable App-Spiegel heißen **`Nova_App_Mirror`** (früher irreführend `Nova_Kernel`).

Siehe: `docs/KEIN_GROK_KERNEL.md` und `G:\Nova-Grok-67\KEIN_GROK_KERNEL.txt`.

## Eigentum der Kernfunktionen

Desktop-Control, Show/Dokumente, Memory, Netzwerk-Scan, Boot-Stick-Tools und
der Owner-Kernel unter `E:\kernel_project` gehören **Christian Schmitt**.  
Grok/xAI beansprucht kein Eigentum daran. Details: `docs/EIGENTUM_OWNER.md`.

## Quick start

```bash
python nova.py --serve
# Dashboard: http://127.0.0.1:18791/
```

## Architecture (post-refactor)

```
nova.py                 # thin entry (~40 lines)
nova_pkg/
  monolith.py           # full compat implementation
  core/                 # types, memory, backends, gate, tools
  features/             # fs, desktop, web, voice, vision, versionguard
  modules/              # watchman, council, dream, proactive
  ui/                   # HTTP server
  bridge/               # MCP, Telegram
tests/                  # stdlib unittest (no pytest required)
docs/REFACTORING_PLAN.md
```

## Tests

```bash
python tests/run_tests.py
```

## Docs

- [Refactoring Plan](docs/REFACTORING_PLAN.md)
- [Package README](nova_pkg/README.md)
- [Core README](nova_pkg/core/README.md)

## Compatibility

`import nova` and `from nova import NovaMemory` keep working.
Implementation is re-exported from `nova_pkg.monolith` until each module
is fully cut over.
