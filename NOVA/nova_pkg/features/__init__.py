"""
Feature tools package — registry binder (P5+P8).

Lazy loading: submodule imports happen on demand so monolith rebind
cannot circular-import a partially initialized feature module.
"""
from __future__ import annotations

from typing import Any, List, Type

# Explicit submodule list for inventory / register_feature_tools
_FEATURE_MODULES = (
    "freedom_tools",
    "system_build_tools",
    "sonic_tools",
    "universal_tools",
    "mirror_tools",
    "soul_tools",
    "foundation_tools",
    "backup",
    "desktop",
    "fs",
    "ha_tools",
    "icloud_tools",
    "integrity_tools",
    "ki_tools",
    "memory_tools",
    "misc",
    "nova_tools",
    "reminder",
    "skill_tools",
    "system",
    "telegram_tools",
    "vision",
    "voice",
    "web",
    "versionguard",
)


def _load_all_tool_classes() -> List[Type]:
    import importlib

    classes: List[Type] = []
    for name in _FEATURE_MODULES:
        try:
            mod = importlib.import_module(f"nova_pkg.features.{name}")
        except Exception:
            continue
        all_names = getattr(mod, "__all__", None)
        if all_names:
            for n in all_names:
                cls = getattr(mod, n, None)
                if cls is not None and isinstance(cls, type):
                    classes.append(cls)
            continue
        # versionguard-style: collect *Tool classes
        for attr in dir(mod):
            if attr.endswith("Tool"):
                cls = getattr(mod, attr, None)
                if isinstance(cls, type) and getattr(cls, "name", None):
                    classes.append(cls)
    return classes


def __getattr__(name: str) -> Any:
    if name == "ALL_FEATURE_TOOL_CLASSES":
        val = _load_all_tool_classes()
        globals()[name] = val
        return val
    if name == "register_feature_tools":
        return register_feature_tools
    # lazy submodule access: from nova_pkg.features import fs
    if name in _FEATURE_MODULES or name in {
        "pathutil",
        "nova_tools",
        "skill_tools",
        "ki_tools",
        "ha_tools",
        "icloud_tools",
        "telegram_tools",
        "memory_tools",
        "integrity_tools",
        "versionguard",
    }:
        import importlib

        mod = importlib.import_module(f"nova_pkg.features.{name}")
        globals()[name] = mod
        return mod
    raise AttributeError(f"module 'nova_pkg.features' has no attribute {name!r}")


def register_feature_tools(registry: Any, memory: Any = None) -> int:
    """Register all extracted feature tools on a CapabilityRegistry."""
    n = 0
    for cls in _load_all_tool_classes():
        try:
            try:
                tool = cls(memory) if memory is not None else cls()
            except TypeError:
                tool = cls()
            if hasattr(registry, "register"):
                registry.register(tool)
            n += 1
        except Exception:
            continue
    return n


__all__ = [
    "ALL_FEATURE_TOOL_CLASSES",
    "register_feature_tools",
]
