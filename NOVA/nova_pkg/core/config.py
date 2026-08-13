"""
nova_pkg.core.config — configuration helpers.

Responsibility: env detection stubs + thin wrappers around memory config.
Full env detection remains in monolith until extracted.
"""
from __future__ import annotations

import os
from typing import Any, Optional


def env_flag(name: str, default: str = "0") -> bool:
    """Return True if environment variable is truthy."""
    v = (os.environ.get(name, default) or default).strip().lower()
    return v in ("1", "true", "yes", "on")


def get_config(memory: Any, key: str, default: str = "") -> str:
    """Read nova_config via memory API."""
    try:
        return memory.get_config(key, default) or default
    except Exception:
        return default


def set_config(memory: Any, key: str, value: str) -> None:
    """Write nova_config via memory API."""
    memory.set_config(key, value)
