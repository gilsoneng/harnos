"""Casca MCP do novo projeto (FastMCP). Requer: pip install fastmcp."""
from __future__ import annotations

try:
    from fastmcp import FastMCP
except ImportError:
    FastMCP = None

from . import ping as _ping

if FastMCP is not None:
    mcp = FastMCP("tools-mcp")

    @mcp.tool()
    def ping() -> str:
        """Ferramenta de exemplo."""
        return _ping()

    def main() -> None:
        mcp.run()
else:
    def main() -> None:  # pragma: no cover
        raise SystemExit("instale fastmcp: pip install fastmcp")


if __name__ == "__main__":
    main()
