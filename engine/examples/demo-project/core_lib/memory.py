"""Casca MCP da fachada de memória. Delega ao MemoryRouter (estrutural/semântico/wiki)."""
from __future__ import annotations

import json
import os

from .memory_router import MemoryRouter
from .indexer import index_memory as _index_memory

_router = MemoryRouter(
    code_root=os.environ.get("HARNESS_CODE_ROOT", "."),
    corpus=os.environ.get("HARNESS_CORPUS", "."),
    vault=os.environ.get("HARNESS_VAULT"),
)

try:
    from fastmcp import FastMCP
except ImportError:
    FastMCP = None

if FastMCP is not None:
    mcp = FastMCP("memory-mcp")

    @mcp.tool()
    def recall(query: str, kind: str = "auto", k: int = 5) -> str:
        """Recupera contexto. kind: auto | structural | semantic | wiki."""
        return json.dumps(_router.recall(query, kind, k), ensure_ascii=False)

    @mcp.tool()
    def index_memory(root: str = ".", force: bool = False) -> str:
        """Indexa arquivos Markdown/TXT no caminho semântico."""
        return json.dumps(_index_memory(root, force), ensure_ascii=False)

    def main() -> None:
        mcp.run()
else:
    def main() -> None:  # pragma: no cover
        raise SystemExit("instale fastmcp: pip install fastmcp")


if __name__ == "__main__":
    main()
