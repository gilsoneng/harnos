"""Validação ponta-a-ponta REAL dos servidores MCP com um cliente MCP (fastmcp).

Não é o Claude Code/Cursor, mas é um cliente MCP de verdade falando o protocolo com
os nossos servidores — prova que as ferramentas funcionam. Pula se fastmcp não estiver
instalado.
"""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "examples" / "demo-project"))

fastmcp = pytest.importorskip("fastmcp")
from core_lib import memory, server  # noqa: E402
from fastmcp import Client  # noqa: E402


def _data(result):
    return getattr(result, "data", getattr(result, "content", result))


def test_tools_server_lists_and_calls():
    async def go():
        async with Client(server.mcp) as c:
            names = {t.name for t in await c.list_tools()}
            assert {"word_count", "slugify"} <= names
            r = await c.call_tool("word_count", {"text": "um dois tres"})
            assert _data(r) == 3
            r2 = await c.call_tool("slugify", {"text": "Olá Mundo!"})
            assert "ol" in str(_data(r2))
    asyncio.run(go())


def test_memory_server_routes_structural():
    async def go():
        async with Client(memory.mcp) as c:
            names = {t.name for t in await c.list_tools()}
            assert {"recall", "index_memory"} <= names
            r = await c.call_tool("recall", {"query": "quem chama word_count"})
            import json
            payload = json.loads(str(_data(r)))
            assert payload["kind"] == "structural"
    asyncio.run(go())
