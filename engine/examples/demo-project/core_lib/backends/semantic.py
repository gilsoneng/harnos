"""Backend semântico — busca fuzzy (Vector DB + reranker).

Pipeline: recuperar top-N (embeddings + vector store) -> rerankear -> top-k.
Real: embeddings via gateway (LiteLLM), armazenamento em pgvector, rerank Cohere/BGE.
Fallback offline: recuperação por sobreposição de tokens + rerank determinístico
(cobertura da query, desempata por concisão). Prova a forma do pipeline sem dependências.
"""
from __future__ import annotations

import os
import json
import urllib.request
from pathlib import Path

from .base import Backend, Result, tokens
from ..indexer import LiteLLMEmbeddings, PgVectorStore, _vector_literal


class SemanticBackend(Backend):
    name = "semantic"

    def __init__(self, corpus: str | Path):
        self.corpus = Path(corpus)
        self.store = PgVectorStore()
        self.embeddings = LiteLLMEmbeddings()
        self.rerank_url = os.environ.get("HARNESS_RERANK_URL", "").rstrip("/")
        self.last_via = "fallback"
        self.errors: list[str] = []
        self.degraded = False

    def available(self) -> bool:
        return bool(self.store.dsn and os.environ.get("HARNESS_LITELLM_URL"))

    # --- pipeline ---
    def retrieve(self, query: str, n: int = 50) -> list[Result]:
        q = tokens(query)
        docs: list[Result] = []
        for f in self.corpus.rglob("*"):
            if f.suffix.lower() not in (".md", ".txt"):
                continue
            text = f.read_text(encoding="utf-8", errors="ignore")
            overlap = len(q & tokens(text))
            if overlap:
                docs.append(Result(f.name, float(overlap), text[:300]))
        docs.sort(key=lambda r: r.score, reverse=True)
        return docs[:n]

    def rerank(self, query: str, docs: list[Result], k: int = 5) -> list[Result]:
        q = tokens(query)
        for d in docs:
            cover = len(q & tokens(d.snippet)) / (len(q) or 1)
            brevity = 1.0 / (1 + len(d.snippet) / 300)
            d.score = round(cover + 0.1 * brevity, 4)   # cross-encoder-like determinístico
        docs.sort(key=lambda r: r.score, reverse=True)
        return docs[:k]

    def search(self, query: str, k: int = 5) -> list[Result]:
        self.errors = []
        self.degraded = False
        if self.available():
            try:
                results = self._vector_search(query, 50)
                if self.rerank_url:
                    try:
                        results = self._remote_rerank(query, results, k)
                        self.last_via = "pgvector+bge"
                        return results
                    except Exception as exc:  # rerank degrada para ordenação vetorial
                        self.errors.append(f"reranker: {exc}")
                        self.degraded = True
                self.last_via = "pgvector"
                return results[:k]
            except Exception as exc:
                self.errors.append(f"semantic: {exc}")
                self.degraded = True
        self.last_via = "fallback"
        return self.rerank(query, self.retrieve(query, 50), k)

    def _vector_search(self, query: str, n: int) -> list[Result]:
        vector = self.embeddings.embed([query])[0]
        with self.store.connect() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT source, 1 - (embedding <=> %s::vector) AS score, content
                FROM memory_chunks
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """, (_vector_literal(vector), _vector_literal(vector), n))
            return [Result(row[0], float(row[1]), row[2]) for row in cur.fetchall()]

    def _remote_rerank(self, query: str, docs: list[Result], k: int) -> list[Result]:
        if not docs:
            return []
        body = json.dumps({"query": query, "texts": [doc.snippet for doc in docs],
                           "truncate": True, "raw_scores": False}).encode()
        request = urllib.request.Request(f"{self.rerank_url}/rerank", data=body,
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            payload = json.load(response)
        ranked: list[Result] = []
        for item in payload:
            index = int(item["index"])
            doc = docs[index]
            ranked.append(Result(doc.source, float(item["score"]), doc.snippet))
        ranked.sort(key=lambda result: result.score, reverse=True)
        return ranked[:k]
