"""
nova_pkg.ui.server — HTTP server facade.

Responsibility: expose NovaHTTPHandler / ThreadingHTTPServer for serve mode.
Full route table remains in monolith._NovaHTTPHandler until full UI cut-over.
"""
from __future__ import annotations

from typing import Any


def __getattr__(name: str) -> Any:
    """Lazy re-export from monolith (avoids import cycles with templates)."""
    if name in (
        "NovaHTTPHandler",
        "ThreadingHTTPServer",
        "_NovaHTTPHandler",
        "_ThreadingHTTPServer",
    ):
        from nova_pkg import monolith as m

        if name == "NovaHTTPHandler":
            val = m._NovaHTTPHandler
        elif name == "ThreadingHTTPServer":
            val = m._ThreadingHTTPServer
        else:
            val = getattr(m, name)
        globals()[name] = val
        return val
    raise AttributeError(name)


__all__ = [
    "NovaHTTPHandler",
    "ThreadingHTTPServer",
    "_NovaHTTPHandler",
    "_ThreadingHTTPServer",
]
