"""Backend wiki — notas legíveis (Obsidian + Hermes).

Real: vault do Obsidian exposto por MCP (Open Second Brain). Aqui lemos direto os .md
do vault (mesma ideia: o agente lê markdown durável de decisões/contexto).
"""
from __future__ import annotations

import os
from pathlib import Path

from .base import Backend, Result, tokens


class WikiBackend(Backend):
    name = "wiki"

    def __init__(self, vault: str | Path | None = None):
        self.vault = Path(vault or os.environ.get("HARNESS_VAULT", "."))

    def available(self) -> bool:
        return self.vault.exists()

    def search(self, query: str, k: int = 5) -> list[Result]:
        if not self.available():
            return []
        q = tokens(query)
        scored: list[Result] = []
        for md in self.vault.rglob("*.md"):
            text = md.read_text(encoding="utf-8", errors="ignore")
            overlap = len(q & tokens(text))
            if overlap:
                snippet = next((ln for ln in text.splitlines() if ln.strip()), md.stem)
                scored.append(Result(md.name, float(overlap), snippet[:200]))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:k]
