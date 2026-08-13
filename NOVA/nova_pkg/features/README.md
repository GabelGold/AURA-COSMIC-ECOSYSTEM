# nova_pkg.features

User-facing capability tools extracted in **P5**.

## Modules

| File | Tools | Status |
|------|------:|--------|
| `pathutil.py` | path helpers | extracted |
| `fs.py` | 6 | **SSOT** |
| `desktop.py` | 4 | SSOT |
| `web.py` | 3 | SSOT |
| `voice.py` / `vision.py` / `system.py` | 4 / 3 / 3 | SSOT |
| `memory_tools.py` | 7 | SSOT |
| `reminder.py` / `backup.py` | 3 / 4 | SSOT |
| `misc.py` | 13 | SSOT |
| `nova_tools.py` | **107** | P8 SSOT |
| `skill_tools.py` | 9 | P8 |
| `ki_tools.py` | 13 | P8 |
| `ha_tools.py` | 4 | P8 |
| `icloud_tools.py` | 8 | P8 |
| `telegram_tools.py` | 4 | P8 |
| `versionguard.py` | 3 | earlier |

**Total bound classes:** ~195 via `ALL_FEATURE_TOOL_CLASSES` (+ VersionGuard).

Helpers still in monolith are loaded via `_hydrate()` at feature-module import.

## Registry binder

```python
from nova_pkg.features import register_feature_tools
register_feature_tools(registry, memory)
```

## P7 rebind

At end of `nova_pkg.monolith`, class names like `FsReadTool` are reassigned to the
package implementations so `from nova_pkg.monolith import FsReadTool` uses the
extracted code.
