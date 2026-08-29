"""Backend estrutural — grafo do código (relações exatas).

Real: Graphify (grafo do AST, determinístico, sem embeddings) via CLI, se instalado.
Fallback: varre .py com o módulo ast e responde 'quem define/chama o quê' localmente.
Nos dois casos é DETERMINÍSTICO e barato em token (não passa pelo RAG).
"""
from __future__ import annotations

import ast
import shutil
import subprocess
from pathlib import Path

from .base import Backend, Result, tokens


class StructuralBackend(Backend):
    name = "structural"

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def available(self) -> bool:
        return shutil.which("graphify") is not None

    def search(self, query: str, k: int = 5) -> list[Result]:
        if self.available():
            return self._graphify(query, k)
        return self._local(query, k)

    def _graphify(self, query: str, k: int) -> list[Result]:  # pragma: no cover
        out = subprocess.run(["graphify", "query", query], cwd=str(self.root),
                             capture_output=True, text=True, timeout=30)
        return [Result("graphify", 1.0, line) for line in out.stdout.splitlines()[:k]]

    def _local(self, query: str, k: int) -> list[Result]:
        q = tokens(query)
        hits: list[Result] = []
        for py in self.root.rglob("*.py"):
            try:
                tree = ast.parse(py.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = node.name
                    if tokens(name) & q:
                        kind = type(node).__name__.replace("Def", "").lower()
                        calls = sorted({c.func.id for c in ast.walk(node)
                                        if isinstance(c, ast.Call)
                                        and isinstance(c.func, ast.Name)})
                        rel = f"{kind} {name} @ {py.name}" + (
                            f" chama: {', '.join(calls)}" if calls else "")
                        hits.append(Result(f"{py.name}:{name}", 1.0, rel))
        return hits[:k]
