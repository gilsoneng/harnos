from __future__ import annotations

import ast
import os
import shutil
import subprocess
from pathlib import Path

from .semantic import Result, SemanticBackend, tokens


def route_kind(query: str) -> str:
    q = query.lower()
    if any(word in q for word in ("função", "classe", "chama", "importa", "schema")):
        return "structural"
    if any(word in q for word in ("decisão", "nota", "contexto", "cliente")):
        return "wiki"
    return "semantic"


class MemoryRouter:
    def __init__(self, code_root: str | Path = ".", corpus: str | Path = "."):
        self.root = Path(code_root)
        self.semantic = SemanticBackend(corpus)
        self.vault = Path(os.environ.get("HARNESS_VAULT", str(corpus)))

    def recall(self, query: str, kind: str = "auto", k: int = 5) -> dict:
        chosen = route_kind(query) if kind == "auto" else kind
        if chosen == "structural":
            results, via, errors = self._structural(query, k), "ast", []
        elif chosen == "wiki":
            results, via, errors = self._wiki(query, k), "markdown-vault", []
        else:
            results = self.semantic.search(query, k)
            via, errors = self.semantic.last_via, self.semantic.errors
        payload = {"kind": chosen, "via": via,
                   "results": [result.__dict__ for result in results]}
        if errors:
            payload.update({"degraded": True, "errors": errors})
        return payload

    def _structural(self, query: str, k: int) -> list[Result]:
        if shutil.which("graphify"):
            try:
                done = subprocess.run(["graphify", "query", query], cwd=self.root,
                                      capture_output=True, text=True, timeout=30)
                if done.returncode == 0:
                    return [Result("graphify", 1.0, line) for line in done.stdout.splitlines()[:k]]
            except (OSError, subprocess.TimeoutExpired):
                pass
        wanted, found = tokens(query), []
        for path in self.root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and tokens(node.name) & wanted:
                    found.append(Result(f"{path.name}:{node.name}", 1.0,
                                        f"{type(node).__name__} {node.name} @ {path.name}"))
        return found[:k]

    def _wiki(self, query: str, k: int) -> list[Result]:
        wanted, found = tokens(query), []
        for path in self.vault.rglob("*.md") if self.vault.exists() else []:
            text = path.read_text(encoding="utf-8", errors="ignore")
            score = len(wanted & tokens(text))
            if score:
                found.append(Result(path.name, float(score), text[:300]))
        return sorted(found, key=lambda result: result.score, reverse=True)[:k]
