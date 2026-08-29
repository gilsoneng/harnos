"""Casca MCP sobre a core-lib (FastMCP). Lançada pelo cliente em runtime (stdio).

Requer `pip install fastmcp`. As ferramentas apenas delegam para a core-lib —
nenhuma lógica duplicada.
"""
from __future__ import annotations

try:
    from fastmcp import FastMCP
except ImportError:  # deixa o arquivo importável mesmo sem a dependência
    FastMCP = None

from . import slugify as _slugify
from . import word_count as _word_count

if FastMCP is not None:
    mcp = FastMCP("tools-mcp")

    @mcp.tool()
    def word_count(text: str) -> int:
        """Conta as palavras de um texto."""
        return _word_count(text)

    @mcp.tool()
    def slugify(text: str) -> str:
        """Transforma um texto em slug."""
        return _slugify(text)

    def main() -> None:
        mcp.run()  # transporte stdio por padrão
else:
    def main() -> None:  # pragma: no cover
        raise SystemExit("instale fastmcp: pip install fastmcp")


if __name__ == "__main__":
    main()
