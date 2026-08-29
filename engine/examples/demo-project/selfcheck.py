"""Self-check dos servidores MCP na sua máquina, sem precisar de cliente.
Rode:  python selfcheck.py
Esperado: lista as tools e mostra word_count e recall funcionando.
"""
import asyncio
import json

from fastmcp import Client

from core_lib import memory, server


async def main() -> None:
    async with Client(server.mcp) as c:
        tools = [t.name for t in await c.list_tools()]
        print("tools-mcp:", tools)
        r = await c.call_tool("word_count", {"text": "harness rodando na sua maquina"})
        print("word_count ->", getattr(r, "data", r))
        r2 = await c.call_tool("slugify", {"text": "Olá Mundo do Harness"})
        print("slugify   ->", getattr(r2, "data", r2))

    async with Client(memory.mcp) as c:
        r3 = await c.call_tool("recall", {"query": "quem chama word_count"})
        payload = json.loads(str(getattr(r3, "data", r3)))
        print("recall    -> kind:", payload["kind"], "| via:", payload["via"])

    print("\nOK — servidores MCP saudáveis nesta máquina.")


if __name__ == "__main__":
    asyncio.run(main())
