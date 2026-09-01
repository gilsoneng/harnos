"""Contract tests de paridade CLI ↔ painel (Fase 4 / U3).

Offline (sem docker, sem rede): a API do painel usa TestClient (como
tests/test_ui.py) e a CLI usa o runner `harness.cli.main` com saída `--json`.
O objetivo é provar que os dois caminhos enxergam o MESMO estado declarativo:

  (a) plan: mesmas mudanças (ação/rid/kind) e mesmo resumo;
  (b) status/enabled: após um apply pelo painel, o `status --json` da CLI e o
      snapshot da API contam a mesma história (saúde e habilitação coerentes);
  (c) capabilities: a lista servida pela API é exatamente o catálogo que a
      camada da CLI/engine carrega (harness/capabilities.yaml).
"""
import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from harness import cli
from harness.capability import CapabilityCatalog
from harness.ui.app import create_app
from harness.ui.service import ControlPlane, ProjectRegistry

ORIGIN = {"Origin": "http://127.0.0.1:8765"}


def _project(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "components.yaml").write_text("""
harness:
  name: contract-test
  clients: []
components:
  - id: sources
    type: external
    enabled: true
    provides: [sources]
    consumes: []
    module: {}
  - id: model-gateway
    type: service
    enabled: false
    provides: [model-api]
    consumes: []
    module:
      driver: compose
      manage: true
      file: engine/stack/docker-compose.yml
      service: litellm
      required_env: [OPENAI_API_KEY]
""".lstrip(), encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("# Regras\n", encoding="utf-8")
    stack = tmp_path / "engine/stack"
    stack.mkdir(parents=True)
    (stack / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")
    (stack / ".env").write_text("OPENAI_API_KEY=super-secret\n", encoding="utf-8")
    (stack / "litellm.yaml").write_text("model_list: []\n", encoding="utf-8")
    (stack / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    return tmp_path


def _client(tmp_path: Path) -> tuple[TestClient, str, Path]:
    control = ControlPlane(ProjectRegistry(tmp_path / "registry.json"))
    client = TestClient(create_app(control, session_token="contract-token"))
    assert client.post("/api/v1/session/bootstrap?token=contract-token").status_code == 200
    root = _project(tmp_path / "project")
    project = client.post("/api/v1/projects", json={"path": str(root)}, headers=ORIGIN).json()
    return client, project["id"], root


def _cli_json(capsys, *args: str):
    capsys.readouterr()  # limpa qualquer saída anterior
    code = cli.main(list(args))
    return code, json.loads(capsys.readouterr().out)


def _wait_job(client: TestClient, job_id: str) -> dict:
    for _ in range(200):
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(0.05)
    raise AssertionError("job não terminou a tempo")


def test_plan_parity_between_cli_json_and_api(tmp_path, capsys):
    client, pid, root = _client(tmp_path)
    api_plan = client.post(f"/api/v1/projects/{pid}/plan", json={}, headers=ORIGIN)
    assert api_plan.status_code == 200
    api_data = api_plan.json()

    code, cli_data = _cli_json(capsys, "--project", str(root), "plan", "--json")
    assert code == 0

    api_changes = {(c["action"], c["rid"], c["kind"]) for c in api_data["changes"]}
    cli_changes = {(c["action"], c["rid"], c["kind"]) for c in cli_data["changes"]}
    assert api_changes == cli_changes
    assert api_data["summary"] == cli_data["summary"]
    assert api_data["hasChanges"] == cli_data["has_changes"]
    # O plano de ambos os lados enxerga o componente habilitado do projeto.
    assert any(rid == "sources" for _, rid, _ in api_changes)


def test_status_and_enabled_are_coherent_after_panel_apply(tmp_path, capsys):
    client, pid, root = _client(tmp_path)
    plan = client.post(f"/api/v1/projects/{pid}/plan", json={}, headers=ORIGIN).json()
    started = client.post(f"/api/v1/projects/{pid}/apply", json={"planId": plan["planId"]}, headers=ORIGIN)
    assert started.status_code == 202
    job = _wait_job(client, started.json()["id"])
    assert job["status"] == "completed", job.get("error")

    code, cli_status = _cli_json(capsys, "--project", str(root), "status", "--json")
    assert code == 0
    assert cli_status, "apply pelo painel deve produzir state visível na CLI"

    snapshot = client.get(f"/api/v1/projects/{pid}/snapshot").json()
    by_id = {component["id"]: component for component in snapshot["components"]}

    shared = set(cli_status) & set(by_id)
    assert shared, "state da CLI e snapshot do painel devem compartilhar componentes"
    for rid in shared:
        # Mesma fonte de verdade: a saúde reportada pela CLI é a do snapshot.
        assert by_id[rid]["health"] == cli_status[rid]["health"]
        # Um recurso presente no state aplicado está habilitado no spec dos dois lados.
        assert by_id[rid]["enabled"] is True

    # O componente desabilitado não entra no state aplicado e o snapshot concorda.
    assert "model-gateway" not in cli_status
    assert by_id["model-gateway"]["enabled"] is False
    assert by_id["model-gateway"]["operationalState"] == "inactive"

    # `harness validate` (CLI) conta os mesmos habilitados que o snapshot.
    capsys.readouterr()
    assert cli.main(["--project", str(root), "validate"]) == 0
    out = capsys.readouterr().out
    enabled_api = sum(1 for component in snapshot["components"] if component["enabled"])
    assert f"{enabled_api} componentes habilitados" in out


def test_capability_catalog_parity_between_api_and_cli_layer(tmp_path):
    client, _, _ = _client(tmp_path)
    served = client.get("/api/v1/capabilities")
    assert served.status_code == 200
    payload = served.json()

    catalog = CapabilityCatalog()  # o mesmo catálogo default que a camada CLI/engine carrega
    assert payload["capabilities"] == catalog.list()
    assert payload["profiles"] == catalog.list_profiles()
    assert {item["id"] for item in payload["capabilities"]} == set(catalog.capabilities)
    assert {item["id"] for item in payload["profiles"]} == set(catalog.profiles)
