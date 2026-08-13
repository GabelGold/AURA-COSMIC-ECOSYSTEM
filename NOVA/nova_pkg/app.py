"""
nova_pkg.app — application entry orchestration.

Responsibility: start serve / CLI by delegating to monolith.main.
"""
from __future__ import annotations

from typing import Optional


def main(argv: Optional[list] = None) -> int:
    """Run NOVA main (compat with monolith entry)."""
    import sys
    from nova_pkg import monolith as m
    if argv is not None:
        sys.argv = [sys.argv[0]] + list(argv)
    # monolith defines main()
    if hasattr(m, "main"):
        result = m.main()
        return int(result or 0)
    return 1


def serve(port: int = 18791) -> int:
    """Convenience: serve on port."""
    return main(["--serve", "--port", str(port)])
