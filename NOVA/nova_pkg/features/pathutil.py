"""
nova_pkg.features.pathutil — shared path helpers for feature tools.

Extracted from monolith `_cap_resolve_path` / `_cap_truncate`.
"""
from __future__ import annotations

import os
from pathlib import Path


def cap_truncate(s: str, n: int = 4000) -> str:
    """Truncate long strings for tool summaries."""
    if s is None:
        return ""
    if len(s) <= n:
        return s
    return s[:n] + "\n...[truncated " + str(len(s) - n) + " chars]"  # noqa: intentional


def cap_resolve_path(p: str) -> Path:
    """Expand ~ and env vars; return absolute Path."""
    return Path(os.path.expandvars(os.path.expanduser(p))).resolve()


# Monolith-compatible names
_cap_truncate = cap_truncate
_cap_resolve_path = cap_resolve_path

__all__ = ["cap_truncate", "cap_resolve_path", "_cap_truncate", "_cap_resolve_path"]
