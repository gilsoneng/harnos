"""Router de memória — a regra de ouro: estrutural->Graphify, semântico->Vector DB,
humano->Obsidian. Mandar tudo pro RAG é o erro que queima token; o router evita isso.
"""
from __future__ import annotations

from pathlib import Path

from .backends import Result
from .backends.semantic import SemanticBackend
from .backends.structural import StructuralBackend
from .backends.wiki import WikiBackend

_STRUCTURAL_HINTS = {"chama", "calls", "importa", "imports", "depende", "depends",
                     "quem", "usa", "uses", "função", "function", "classe", "class",
                     "schema", "referencia"}
_WIKI_HINTS = {"decisão", "decisao", "decision", "nota", "note", "reunião", "reuniao",
               "porque", "why", "contexto", "cliente"}


def route_kind(query: str) -> str:
    q = query.lower()
    if any(h in q for h in _STRUCTURAL_HINTS):
        return "structural"
    if any(h in q for h in _WIKI_HINTS):
        return "wiki"
    return "semantic"


class MemoryRouter:
    def __init__(self, code_root: str | Path = ".", corpus: str | Path = ".",
                 vault: str | Path | None = None):
        self.backends = {
            "structural": StructuralBackend(code_root),
            "semantic": SemanticBackend(corpus),
            "wiki": WikiBackend(vault),
        }

    def recall(self, query: str, kind: str = "auto", k: int = 5) -> dict:
        chosen = route_kind(query) if kind == "auto" else kind
        backend = self.backends[chosen]
        results: list[Result] = backend.search(query, k)
        via = getattr(backend, "last_via", backend.name)
        payload = {
            "kind": chosen,
            "via": via if via != "fallback" else backend.name + " (fallback)",
            "results": [r.__dict__ for r in results],
        }
        errors = list(getattr(backend, "errors", []))
        degraded = bool(getattr(backend, "degraded", False) or errors)
        if degraded:
            payload["degraded"] = True
        if errors:
            payload["errors"] = errors
        return payload
