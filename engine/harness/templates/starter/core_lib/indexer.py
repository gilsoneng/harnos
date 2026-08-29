from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit


def vector_literal(values) -> str:
    return "[" + ",".join(f"{float(value):.9g}" for value in values) + "]"


def chunk_text(text: str, size: int = 1200, overlap: int = 200) -> list[str]:
    text = text.replace("\r\n", "\n").strip()
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind("\n\n", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [chunk for chunk in chunks if chunk]


class LiteLLMEmbeddings:
    def __init__(self):
        self.url = os.environ.get("HARNESS_LITELLM_URL", "http://127.0.0.1:4000").rstrip("/")
        self.model = os.environ.get("HARNESS_EMBEDDING_MODEL", "embed")
        self.token = os.environ.get("LITELLM_MASTER_KEY", "")

    def _foundry_embeddings_url(self) -> str:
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
            headers={"Content-Type": "application/json", "api-key": key}, method="POST")
        with urllib.request.urlopen(request, timeout=30) as response:
            data = sorted(json.load(response)["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in data]

    def _backend(self) -> str:
        # HARNESS_EMBED_BACKEND explícito vence; senão deriva do provider (compat).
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
            headers["Authorization"] = "Bearer " + key
        payload: dict = {"input": texts}
        if model:
            payload["model"] = model
        request = urllib.request.Request(base + "/v1/embeddings",
            data=json.dumps(payload).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=60) as response:
            data = sorted(json.load(response)["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in data]

    def _embed_litellm(self, texts: list[str]) -> list[list[float]]:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = urllib.request.Request(self.url + "/v1/embeddings",
            data=json.dumps({"model": self.model, "input": texts}).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=30) as response:
            data = sorted(json.load(response)["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in data]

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
    def __init__(self):
        self.dsn = os.environ.get("HARNESS_DATABASE_URL", "")

    def connect(self):
        if not self.dsn:
            raise RuntimeError("HARNESS_DATABASE_URL não configurada")
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError('instale: pip install "harnos[memory]"') from exc
        return psycopg.connect(self.dsn)

    def ensure_schema(self, conn):
        # Dimensão do vetor configurável: text-embedding-3-small = 1536 (default);
        # modelos locais (bge-m3=1024, nomic-embed-text=768) exigem outro valor.
        # Trocar a dimensão exige reindexar do zero (uma tabela não mistura dims).
        dim = int(os.environ.get("HARNESS_EMBED_DIM", "1536"))
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(f"CREATE TABLE IF NOT EXISTS memory_chunks (source TEXT, chunk_index INT, "
                        f"content_hash TEXT NOT NULL, content TEXT NOT NULL, embedding vector({dim}) NOT NULL, "
                        f"updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY(source, chunk_index))")
            cur.execute("CREATE INDEX IF NOT EXISTS memory_chunks_embedding_hnsw ON memory_chunks "
                        "USING hnsw (embedding vector_cosine_ops)")
        conn.commit()


@dataclass
class Summary:
    files: int = 0
    indexed: int = 0
    skipped: int = 0
    chunks: int = 0
    pruned: int = 0


def index_memory(root: str | Path = ".", force: bool = False) -> dict:
    base, store, embedder = Path(root).resolve(), PgVectorStore(), LiteLLMEmbeddings()
    files = sorted(path for path in base.rglob("*") if path.is_file() and path.suffix.lower() in {".md", ".txt"})
    summary, sources = Summary(files=len(files)), {path.relative_to(base).as_posix() for path in files}
    with store.connect() as conn:
        store.ensure_schema(conn)
        with conn.cursor() as cur:
            for path in files:
                source, raw = path.relative_to(base).as_posix(), path.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                cur.execute("SELECT content_hash FROM memory_chunks WHERE source=%s LIMIT 1", (source,))
                row = cur.fetchone()
                if row and row[0] == digest and not force:
                    summary.skipped += 1
                    continue
                chunks = chunk_text(raw.decode("utf-8", errors="ignore"))
                vectors = embedder.embed(chunks)
                cur.execute("DELETE FROM memory_chunks WHERE source=%s", (source,))
                for index, (content, vector) in enumerate(zip(chunks, vectors, strict=True)):
                    cur.execute("INSERT INTO memory_chunks(source,chunk_index,content_hash,content,embedding) "
                                "VALUES(%s,%s,%s,%s,%s::vector)",
                                (source, index, digest, content, vector_literal(vector)))
                summary.indexed += 1
                summary.chunks += len(chunks)
            cur.execute("SELECT DISTINCT source FROM memory_chunks")
            stale = {row[0] for row in cur.fetchall()} - sources
            if stale:
                cur.execute("DELETE FROM memory_chunks WHERE source=ANY(%s)", (list(stale),))
            summary.pruned = len(stale)
        conn.commit()
    return asdict(summary)
