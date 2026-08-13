"""
nova_pkg.bridge.mcp — MCP bridge for Claude Desktop.

Responsibility: manifest / tools listing / invoke endpoints.
Currently served by monolith HTTP handler; this module documents the API surface
and will own the handlers after cut-over.
"""
from __future__ import annotations

# Extraction targets (monolith HTTP):
#   _api_manifest(), _api_tools_listing(), _api_invoke_tool()

__all__: list = []
