"""
nova_pkg.core.mono_lazy — selective, lazy hydration from monolith.

Binds only free names referenced in a feature module (AST scan).
Never re-enters a partially-initialized monolith import (uses sys.modules).
"""
from __future__ import annotations

import ast
import builtins
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional, Set

_BUILTIN_NAMES = set(dir(builtins))


def free_names_from_source(source: str) -> Set[str]:
    """Return names loaded but not assigned/imported in this module source."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()

    assigned: Set[str] = set()
    loaded: Set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                assigned.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assigned.add(node.name)
            for arg in list(node.args.args) + list(getattr(node.args, "kwonlyargs", []) or []):
                assigned.add(arg.arg)
            if getattr(node.args, "vararg", None) is not None:
                assigned.add(node.args.vararg.arg)
            if getattr(node.args, "kwarg", None) is not None:
                assigned.add(node.args.kwarg.arg)
        elif isinstance(node, ast.ClassDef):
            assigned.add(node.name)
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                assigned.add(a.asname or a.name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                assigned.add(a.asname or a.name.split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            assigned.add(node.name)

    return loaded - assigned - _BUILTIN_NAMES


@lru_cache(maxsize=64)
def free_names_from_file(path: str) -> frozenset:
    p = Path(path)
    if not p.is_file():
        return frozenset()
    try:
        src = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return frozenset()
    return frozenset(free_names_from_source(src))


def _get_monolith():
    """Return monolith module without re-entering a partial import cycle."""
    m = sys.modules.get("nova_pkg.monolith")
    if m is not None:
        return m
    # Not loaded yet — safe to import fully
    try:
        import importlib

        return importlib.import_module("nova_pkg.monolith")
    except Exception:
        return None


def selective_hydrate(
    module_globals: Dict[str, Any],
    *,
    module_file: Optional[str] = None,
    source: Optional[str] = None,
    force_names: Optional[Set[str]] = None,
) -> Dict[str, str]:
    """
    Bind free names from monolith into module_globals.

    Returns mapping name -> 'bound'|'missing'|'skipped'|'no_monolith'.
    """
    status: Dict[str, str] = {}
    needed: Set[str] = set(force_names or ())
    if source:
        needed |= free_names_from_source(source)
    elif module_file:
        needed |= set(free_names_from_file(module_file))

    needed = {n for n in needed if n not in module_globals and not n.startswith("__")}
    if not needed:
        return status

    m = _get_monolith()
    if m is None:
        for n in needed:
            status[n] = "no_monolith"
        return status

    for name in sorted(needed):
        if name in module_globals:
            status[name] = "skipped"
            continue
        if hasattr(m, name):
            try:
                module_globals[name] = getattr(m, name)
                status[name] = "bound"
            except Exception:
                status[name] = "missing"
        else:
            status[name] = "missing"
    return status


def install_module_hydrate(module_name: str) -> Dict[str, str]:
    mod = sys.modules.get(module_name)
    if mod is None:
        return {}
    return selective_hydrate(mod.__dict__, module_file=getattr(mod, "__file__", None))


__all__ = [
    "free_names_from_source",
    "free_names_from_file",
    "selective_hydrate",
    "install_module_hydrate",
]
