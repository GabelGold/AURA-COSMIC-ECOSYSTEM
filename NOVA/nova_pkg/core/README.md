# nova_pkg.core

Core of NOVA: types, memory, backends, tools base, approval gate, config.

| File | Responsibility | Status |
|------|----------------|--------|
| `types.py` | CapResult, risk constants, Turn DTO | **extracted** |
| `config.py` | env_flag, get/set_config wrappers | **extracted** |
| `tools_base.py` | CapabilityTool, MemoryBackedTool | **extracted** |
| `gate.py` | Pure policy + ApprovalGate facade | **partial** |
| `memory.py` | NovaMemory re-export | facade |
| `backends.py` | Backend hierarchy re-export | facade |

## Security

`ApprovalGate` is the only path that may execute HIGH/CRITICAL tools.
`should_require_approval()` is a pure policy helper for tests — not a bypass.
