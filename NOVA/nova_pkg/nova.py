#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# (C) 2026 Christian Schmitt - All Rights Reserved
# NOVA entry point — modular package (nova_pkg) + monolith compat
# ============================================================
"""
NOVA — Portable Personal Memory for Any AI
==========================================

Thin entry. Implementation lives in ``nova_pkg``
(see docs/REFACTORING_PLAN.md).

Compatibility: ``import nova`` still exposes the full public API via
re-export from ``nova_pkg.monolith``.

Usage::

    python nova.py --serve
    python nova.py --chat "hallo"
    python -c "import nova; print(nova.NOVA_PKG_VERSION)"
"""
from __future__ import annotations

import sys


def _early_single_instance_guard() -> None:
    """
    Before loading the monolith: if another NOVA already serves, exit fast.

    Browsers/tabs share that one process (same memory/UI). A second
    ``--serve`` must not run in parallel — open the same URL instead.
    """
    argv = sys.argv[1:]
    if "--serve" not in argv and "serve" not in argv:
        return
    # Explicit escape hatch for emergency dual-bind experiments only
    if "--force-serve" in argv or "--allow-multi-serve" in argv:
        return
    if __import__("os").environ.get("NOVA_ALLOW_MULTI_SERVE", "").strip() in (
        "1",
        "true",
        "yes",
    ):
        return
    if __import__("os").environ.get("NOVA_GUARD_CHILD", "").strip():
        return

    port = 18791
    host = "127.0.0.1"
    for i, a in enumerate(argv):
        if a in ("--port", "-p") and i + 1 < len(argv):
            try:
                port = int(argv[i + 1])
            except ValueError:
                pass
        elif a.startswith("--port="):
            try:
                port = int(a.split("=", 1)[1])
            except ValueError:
                pass
        if a == "--host" and i + 1 < len(argv):
            host = argv[i + 1]
        elif a.startswith("--host="):
            host = a.split("=", 1)[1]

    try:
        from nova_pkg.core.single_instance import decide, port_in_use

        dec = decide(port=port, host=host)
        if dec.action == "yield":
            print(
                "NOVA Single-Instance: "
                + str(dec.reason)
                + "\n"
                + "  Diese Zweitinstanz beendet sich (kein Parallel-Server).\n"
                + "  Browser: http://"
                + str(host)
                + ":"
                + str(port)
                + " - alle Tabs zeigen denselben Stand."
            )
            raise SystemExit(0)
        # Race window: peer already bound but /health not ready yet
        if port_in_use(port, host):
            print(
                "NOVA Single-Instance: Port "
                + str(port)
                + " belegt - Zweitinstanz beendet sich.\n"
                + "  Browser: http://"
                + str(host)
                + ":"
                + str(port)
            )
            raise SystemExit(0)
    except SystemExit:
        raise
    except Exception as exc:
        # Soft fail - serve_http has a second guard after full load
        print("NOVA Single-Instance early guard skipped: " + str(exc)[:120], file=sys.stderr)


# Must run BEFORE monolith import (heavy load)
if __name__ == "__main__":
    _early_single_instance_guard()

# Re-export full monolith API (scripts, tools, classes)
from nova_pkg.monolith import *  # noqa: F401,F403
from nova_pkg.monolith import main  # explicit

# Prefer package version marker
try:
    from nova_pkg import __version__ as NOVA_PKG_VERSION
except Exception:  # pragma: no cover
    NOVA_PKG_VERSION = "unknown"

if __name__ == "__main__":
    raise SystemExit(main() or 0)
