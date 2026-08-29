import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "examples" / "demo-project"))

from core_lib.backends.base import Result  # noqa: E402
from core_lib.backends.semantic import SemanticBackend  # noqa: E402
from core_lib import indexer as indexer_module  # noqa: E402
from core_lib.indexer import LiteLLMEmbeddings, MemoryIndexer, chunk_text  # noqa: E402


class FakeConn:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def commit(self):
        return None


class FakeStore:
    def __init__(self):
        self.hashes = {}
        self.rows = {}

    def connect(self):
        return FakeConn()

    def ensure_schema(self, conn):
        return None

    def indexed_hash(self, conn, source):
        return self.hashes.get(source)

    def replace(self, conn, source, digest, chunks, embeddings):
        self.hashes[source] = digest
        self.rows[source] = list(zip(chunks, embeddings, strict=False))

    def prune(self, conn, sources):
        stale = set(self.rows) - sources
        for source in stale:
            self.rows.pop(source)
            self.hashes.pop(source)
        return len(stale)


class FakeEmbeddings:
    def embed(self, texts):
        return [[float(index)] * 1536 for index, _ in enumerate(texts)]


def test_chunks_are_deterministic():
    text = ("paragrafo\n\n" * 300).strip()
    assert chunk_text(text) == chunk_text(text)
    assert len(chunk_text(text)) > 1


def test_incremental_index_and_prune(tmp_path):
    store = FakeStore()
    indexer = MemoryIndexer(store, FakeEmbeddings())
    note = tmp_path / "note.md"
    note.write_text("memoria semantica", encoding="utf-8")
    first = indexer.index(tmp_path)
    second = indexer.index(tmp_path)
    note.unlink()
    third = indexer.index(tmp_path)
    assert first.indexed == 1 and first.chunks == 1
    assert second.skipped == 1
    assert third.pruned == 1 and not store.rows


def test_semantic_failure_degrades_to_lexical(tmp_path, monkeypatch):
    (tmp_path / "a.md").write_text("harness portabilidade", encoding="utf-8")
    backend = SemanticBackend(tmp_path)
    backend.store.dsn = "postgresql://configured"
    monkeypatch.setenv("HARNESS_LITELLM_URL", "http://configured")
    monkeypatch.setattr(backend, "_vector_search", lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    results = backend.search("portabilidade", 2)
    assert results and results[0].source == "a.md"
    assert backend.degraded and backend.last_via == "fallback"


def test_rerank_failure_keeps_vector_order(tmp_path, monkeypatch):
    backend = SemanticBackend(tmp_path)
    backend.store.dsn = "postgresql://configured"
    backend.rerank_url = "http://reranker"
    monkeypatch.setenv("HARNESS_LITELLM_URL", "http://configured")
    docs = [Result("a", 0.9, "a"), Result("b", 0.8, "b")]
    monkeypatch.setattr(backend, "_vector_search", lambda *_: docs)
    monkeypatch.setattr(backend, "_remote_rerank", lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    assert backend.search("query", 1)[0].source == "a"
    assert backend.last_via == "pgvector" and backend.degraded


def test_foundry_embeddings_use_resource_route_not_project_route(monkeypatch):
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return b'{"data":[{"index":0,"embedding":[0.1,0.2]}]}'

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setenv("HARNESS_MODEL_PROVIDER", "foundry")
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://example.services.ai.azure.com/api/projects/demo")
    monkeypatch.setenv("FOUNDRY_API_KEY", "test-key")
    monkeypatch.setenv("FOUNDRY_EMBED_MODEL", "text-embedding-3-small")
    monkeypatch.setattr(indexer_module.urllib.request, "urlopen", fake_urlopen)

    assert LiteLLMEmbeddings(timeout=7).embed(["teste"]) == [[0.1, 0.2]]
    request = captured["request"]
    assert request.full_url == "https://example.services.ai.azure.com/models/embeddings?api-version=2024-05-01-preview"
    assert request.get_header("Api-key") == "test-key"
    assert request.get_header("Authorization") is None
    assert captured["timeout"] == 7
