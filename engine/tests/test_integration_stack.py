"""Suíte local opt-in: HARNESS_RUN_INTEGRATION=1 python -m pytest -m integration."""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from harness import engine
from harness.doctor import merged_env, run_doctor
from harness.spec import load_spec

pytestmark = pytest.mark.integration


def _wait_reranker_healthy(timeout: float = 600.0) -> bool:
    """Aguarda o TEI/reranker responder /health=200 (cold-load na CPU é lento).

    Torna a suíte robusta ao aquecimento do modelo: em vez de depender do prazo
    que o chamador passar em HARNESS_HEALTH_TIMEOUT, esperamos ativamente aqui.
    """
    url = os.environ.get("HARNESS_RERANK_URL", "http://127.0.0.1:8080").rstrip("/") + "/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                if response.status == 200:
                    return True
        except Exception:  # noqa: BLE001 — ainda aquecendo/subindo
            pass
        time.sleep(3)
    return False


def _health_floor(env: dict) -> dict:
    # Garante prazo suficiente para o apply esperar o reranker aquecer, mesmo que
    # o ambiente tenha um HARNESS_HEALTH_TIMEOUT curto (ex.: 120 de debug).
    if int(env.get("HARNESS_HEALTH_TIMEOUT", "0") or "0") < 600:
        env["HARNESS_HEALTH_TIMEOUT"] = "600"
    return env


@pytest.mark.skipif(os.environ.get("HARNESS_RUN_INTEGRATION") != "1",
                    reason="integração Docker é opt-in")
def test_local_stack_apply_is_healthy_and_idempotent():
    project = Path(__file__).parents[2]
    spec = load_spec(project / "components.yaml")
    env = _health_floor(merged_env(project, dict(os.environ), spec))
    assert not [check for check in run_doctor(spec, project, env) if check.status == "fail"]
    # Aplica sem exigir mudanças: num stack já de pé o apply é (corretamente) noop.
    # A idempotência é provada pelo segundo apply abaixo; a saúde, pelo status.
    engine.apply(spec, project, env=env)
    # Espera o reranker aquecer antes de exigir health=ok (evita flaky de cold-start).
    assert _wait_reranker_healthy(), "reranker não ficou saudável a tempo"
    status = engine.status(project, spec, env)
    for service in ("model-gateway", "mem-semantic", "reranker", "observability"):
        assert status[service]["health"] == "ok"
    second = engine.apply(spec, project, env=env)
    assert not second.has_changes


@pytest.mark.skipif(os.environ.get("HARNESS_RUN_INTEGRATION") != "1",
                    reason="integração Docker é opt-in")
def test_index_recall_trace_and_reranker_fallback(tmp_path, monkeypatch):
    project = Path(__file__).parents[2]
    spec = load_spec(project / "components.yaml")
    env = _health_floor(merged_env(project, dict(os.environ), spec))
    engine.apply(spec, project, env=env)
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    sys.path.insert(0, str(Path(__file__).parent.parent / "examples" / "demo-project"))
    from core_lib.indexer import MemoryIndexer
    from core_lib.memory_router import MemoryRouter

    (tmp_path / "relevant.md").write_text(
        "portable agent harness with shared MCP memory and pgvector", encoding="utf-8")
    (tmp_path / "noise.md").write_text("chocolate cake recipe", encoding="utf-8")
    summary = MemoryIndexer().index(tmp_path, force=True)
    assert summary.indexed == 2 and summary.chunks == 2

    router = MemoryRouter(corpus=tmp_path)
    # Espera o reranker aquecer e re-tenta o recall até o rerank entrar (pgvector+bge).
    assert _wait_reranker_healthy(), "reranker não ficou saudável a tempo"
    result = router.recall("portable agent memory", "semantic", 1)
    for _ in range(30):
        if result["via"] == "pgvector+bge":
            break
        time.sleep(2)
        result = router.recall("portable agent memory", "semantic", 1)
    assert result["results"][0]["source"] == "relevant.md"
    assert result["via"] == "pgvector+bge"

    # No provider Foundry o embedding NÃO passa pelo LiteLLM (vai direto à rota
    # /models/embeddings do recurso), então quem gera trace no Langfuse é o CHAT.
    # Disparamos uma chamada mínima de chat pelo gateway para produzir um trace.
    gateway = os.environ.get("HARNESS_LITELLM_URL", "http://127.0.0.1:4000").rstrip("/")
    chat_req = urllib.request.Request(
        gateway + "/v1/chat/completions",
        data=json.dumps({"model": "fast",
                         "messages": [{"role": "user", "content": "responda só: ok"}],
                         "max_tokens": 8}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + env["LITELLM_MASTER_KEY"]}, method="POST")
    with urllib.request.urlopen(chat_req, timeout=30) as response:
        assert response.status == 200

    # Langfuse v4: o path /api/public/traces foi substituído por /api/public/v2/*.
    # Aguarda a fila assíncrona (OTel -> ingestão) e confirma observações consultáveis.
    auth = base64.b64encode(
        f'{env["LANGFUSE_PUBLIC_KEY"]}:{env["LANGFUSE_SECRET_KEY"]}'.encode()
    ).decode()
    observations = []
    for _ in range(30):
        request = urllib.request.Request(
            "http://127.0.0.1:3000/api/public/v2/observations",
            headers={"Authorization": "Basic " + auth})
        with urllib.request.urlopen(request, timeout=10) as response:
            observations = json.load(response).get("data", [])
        if observations:
            break
        time.sleep(2)
    assert observations

    compose = ["docker", "compose", "-f", str(project / "engine/stack/docker-compose.yml"),
               "--env-file", str(project / "engine/stack/.env"),
               "--project-name", "harnos"]
    subprocess.run(compose + ["stop", "reranker"], check=True)
    try:
        degraded = router.recall("portable agent memory", "semantic", 1)
        assert degraded["results"] and degraded["via"] == "pgvector"
        assert degraded["degraded"] is True
    finally:
        subprocess.run(compose + ["up", "-d", "reranker"], check=True)
