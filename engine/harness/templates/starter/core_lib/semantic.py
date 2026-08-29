from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .indexer import LiteLLMEmbeddings, PgVectorStore, vector_literal


@dataclass
class Result:
    source: str
    score: float
    snippet: str


def tokens(text: str) -> set[str]:
    return {token for token in re.split(r"[^a-z0-9_]+", text.lower()) if len(token) > 1}


class SemanticBackend:
    def __init__(self, corpus: str | Path):
        self.corpus = Path(corpus)
        self.store = PgVectorStore()
        self.embedder = LiteLLMEmbeddings()
        self.rerank_url = os.environ.get("HARNESS_RERANK_URL", "").rstrip("/")
        self.last_via = "fallback"
        self.errors: list[str] = []

    def search(self, query: str, k: int = 5, prefer_vector: bool = True) -> list[Result]:
        self.errors = []
        if prefer_vector and self.store.dsn and os.environ.get("HARNESS_LITELLM_URL"):
            try:
                docs = self._vector(query, 50)
                if self.rerank_url:
                    try:
                        docs = self._rerank(query, docs, k)
                        self.last_via = "pgvector+bge"
                        return docs
                    except Exception as exc:
                        self.errors.append(f"reranker: {exc}")
                self.last_via = "pgvector"
                return docs[:k]
            except Exception as exc:
                self.errors.append(f"semantic: {exc}")
        self.last_via = "semantic (fallback)"
        wanted = tokens(query)
        found = []
        for path in self.corpus.rglob("*"):
            if path.suffix.lower() not in {".md", ".txt"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            score = len(wanted & tokens(text))
            if score:
                found.append(Result(path.name, float(score), text[:300]))
        return sorted(found, key=lambda item: item.score, reverse=True)[:k]

    def _vector(self, query: str, limit: int) -> list[Result]:
        vector = vector_literal(self.embedder.embed([query])[0])
        with self.store.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT source, 1-(embedding <=> %s::vector), content FROM memory_chunks "
                        "ORDER BY embedding <=> %s::vector LIMIT %s", (vector, vector, limit))
            return [Result(row[0], float(row[1]), row[2]) for row in cur.fetchall()]

    def _rerank(self, query: str, docs: list[Result], k: int) -> list[Result]:
        body = json.dumps({"query": query, "texts": [doc.snippet for doc in docs]}).encode()
        request = urllib.request.Request(self.rerank_url + "/rerank", data=body,
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
        ranked = [Result(docs[item["index"]].source, float(item["score"]),
                         docs[item["index"]].snippet) for item in payload]
        return sorted(ranked, key=lambda item: item.score, reverse=True)[:k]
