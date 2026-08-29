"""Indexa Markdown/TXT no pgvector usando embeddings via LiteLLM."""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from urllib.parse import urlsplit
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


def _vector_literal(values: Iterable[float]) -> str:
    return "[" + ",".join(f"{float(value):.9g}" for value in values) + "]"


def chunk_text(text: str, size: int = 1200, overlap: int = 200) -> list[str]:
    """Deterministic character chunks, preferring paragraph boundaries."""
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        end = min(start + size, len(normalized))
        if end < len(normalized):
            boundary = normalized.rfind("\n\n", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunks.append(normalized[start:end].strip())
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return [chunk for chunk in chunks if chunk]


class LiteLLMEmbeddings:
    def __init__(self, url: str | None = None, model: str | None = None,
                 token: str | None = None, timeout: float = 30):
        self.url = (url or os.environ.get("HARNESS_LITELLM_URL", "http://127.0.0.1:4000")).rstrip("/")
        self.model = model or os.environ.get("HARNESS_EMBEDDING_MODEL", "embed")
        self.token = token or os.environ.get("LITELLM_MASTER_KEY", "")
        self.timeout = timeout

    def _foundry_embeddings_url(self) -> str:
        """Return the resource-level Foundry route required for embeddings.

        Foundry's project endpoint serves chat completions but does not route
        embedding requests.  The same AI Services host exposes embeddings at
        ``/models/embeddings`` instead.  Keeping this derivation here avoids a
        second endpoint setting and ensures the API key never reaches LiteLLM.
        """
        project_endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip()
        parsed = urlsplit(project_endpoint)
        if parsed.scheme != "https" or not parsed.netloc:
            raise RuntimeError("FOUNDRY_PROJECT_ENDPOINT deve ser uma URL HTTPS válida")
        return f"{parsed.scheme}://{parsed.netloc}/models/embeddings?api-version=2024-05-01-preview"

    def _embed_foundry(self, texts: list[str]) -> list[list[float]]:
        key = os.environ.get("FOUNDRY_API_KEY", "")
        model = os.environ.get("FOUNDRY_EMBED_MODEL", "")
        if not key or not model:
            raise RuntimeError("FOUNDRY_API_KEY e FOUNDRY_EMBED_MODEL são obrigatórias para embeddings")
        request = urllib.request.Request(
            self._foundry_embeddings_url(),
            data=json.dumps({"model": model, "input": texts}).encode(),
            headers={"Content-Type": "application/json", "api-key": key},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
            payload = json.load(response)
        ordered = sorted(payload["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in ordered]

    def _backend(self) -> str:
        b = os.environ.get("HARNESS_EMBED_BACKEND", "").strip().lower()
        if b:
            return b
        if os.environ.get("HARNESS_MODEL_PROVIDER", "openai").strip().lower() == "foundry":
            return "foundry"
        return "litellm"

    def _embed_local(self, texts: list[str]) -> list[list[float]]:
        # Embeddings locais via servidor OpenAI-compat (TEI ou Ollama em /v1/embeddings).
        base = os.environ.get("HARNESS_EMBED_URL", "").rstrip("/")
        if not base:
            raise RuntimeError("HARNESS_EMBED_URL é obrigatória para embeddings locais")
        model = os.environ.get("HARNESS_EMBED_MODEL_ID", "")  # Ollama exige; TEI ignora
        key = os.environ.get("HARNESS_EMBED_KEY", "")
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        payload: dict = {"input": texts}
        if model:
            payload["model"] = model
        request = urllib.request.Request(f"{base}/v1/embeddings",
                                         data=json.dumps(payload).encode(),
                                         headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            payload = json.load(response)
        ordered = sorted(payload["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in ordered]

    def _embed_litellm(self, texts: list[str]) -> list[list[float]]:
        body = json.dumps({"model": self.model, "input": texts}).encode()
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(f"{self.url}/v1/embeddings", data=body,
                                         headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
            payload = json.load(response)
        ordered = sorted(payload["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in ordered]

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        backend = self._backend()
        if backend == "foundry":
            return self._embed_foundry(texts)
        if backend in ("tei", "ollama", "local"):
            return self._embed_local(texts)
        return self._embed_litellm(texts)


class PgVectorStore:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ.get("HARNESS_DATABASE_URL", "")

    def connect(self):
        if not self.dsn:
            raise RuntimeError("HARNESS_DATABASE_URL não configurada")
        try:
            import psycopg
        except ImportError as exc:  # pragma: no cover - depende do extra memory
            raise RuntimeError('instale o extra de memória: pip install -e ".[memory]"') from exc
        return psycopg.connect(self.dsn)

    def ensure_schema(self, conn) -> None:
        # Dimensão configurável (text-embedding-3-small=1536; bge-m3=1024;
        # nomic-embed-text=768). Trocar a dimensão exige reindexar do zero.
        dim = int(os.environ.get("HARNESS_EMBED_DIM", "1536"))
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS memory_chunks (
                    source TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content_hash TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding vector({dim}) NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (source, chunk_index)
                )
            """)
            cur.execute("""
                CREATE INDEX IF NOT EXISTS memory_chunks_embedding_hnsw
                ON memory_chunks USING hnsw (embedding vector_cosine_ops)
            """)
        conn.commit()

    def indexed_hash(self, conn, source: str) -> str | None:
        with conn.cursor() as cur:
            cur.execute("SELECT content_hash FROM memory_chunks WHERE source = %s LIMIT 1", (source,))
            row = cur.fetchone()
        return row[0] if row else None

    def replace(self, conn, source: str, content_hash: str,
                chunks: list[str], embeddings: list[list[float]]) -> None:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM memory_chunks WHERE source = %s", (source,))
            for index, (content, embedding) in enumerate(zip(chunks, embeddings, strict=True)):
                cur.execute("""
                    INSERT INTO memory_chunks
                        (source, chunk_index, content_hash, content, embedding)
                    VALUES (%s, %s, %s, %s, %s::vector)
                """, (source, index, content_hash, content, _vector_literal(embedding)))

    def prune(self, conn, sources: set[str]) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT source FROM memory_chunks")
            stale = {row[0] for row in cur.fetchall()} - sources
            if stale:
                cur.execute("DELETE FROM memory_chunks WHERE source = ANY(%s)", (list(stale),))
        return len(stale)


@dataclass
class IndexSummary:
    files: int = 0
    indexed: int = 0
    skipped: int = 0
    chunks: int = 0
    pruned: int = 0


class MemoryIndexer:
    def __init__(self, store: PgVectorStore | None = None,
                 embeddings: LiteLLMEmbeddings | None = None):
        self.store = store or PgVectorStore()
        self.embeddings = embeddings or LiteLLMEmbeddings()

    def index(self, root: str | Path = ".", force: bool = False) -> IndexSummary:
        base = Path(root).resolve()
        files = sorted(path for path in base.rglob("*")
                       if path.is_file() and path.suffix.lower() in {".md", ".txt"}
                       and ".harness" not in path.parts)
        summary = IndexSummary(files=len(files))
        sources = {path.relative_to(base).as_posix() for path in files}
        with self.store.connect() as conn:
            self.store.ensure_schema(conn)
            for path in files:
                source = path.relative_to(base).as_posix()
                raw = path.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                if not force and self.store.indexed_hash(conn, source) == digest:
                    summary.skipped += 1
                    continue
                chunks = chunk_text(raw.decode("utf-8", errors="ignore"))
                vectors = self.embeddings.embed(chunks)
                self.store.replace(conn, source, digest, chunks, vectors)
                summary.indexed += 1
                summary.chunks += len(chunks)
            summary.pruned = self.store.prune(conn, sources)
            conn.commit()
        return summary


def index_memory(root: str | Path = ".", force: bool = False) -> dict:
    return MemoryIndexer().index(root, force).__dict__
