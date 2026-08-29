"""core-lib de exemplo: a lógica real vive aqui, uma vez.

O servidor MCP (server.py), o CLI (cli.py) e a memória (memory.py) são cascas
finas sobre estas funções — mesma lógica em qualquer cliente.
"""
from __future__ import annotations


def word_count(text: str) -> int:
    """Conta palavras — exemplo de função de negócio determinística."""
    return len(text.split())


def slugify(text: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s
