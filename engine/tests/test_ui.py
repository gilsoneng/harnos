from pathlib import Path

from fastapi.testclient import TestClient

from harness.ui.app import create_app
from harness.ui.service import ControlPlane, ProjectRegistry


def _project(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "components.yaml").write_text("""
harness:
  name: ui-test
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
    (stack / ".env.example").write_text("OPENAI_API_KEY=\nHARNESS_LITELLM_URL=http://127.0.0.1:4000\n", encoding="utf-8")
    (stack / ".env").write_text("OPENAI_API_KEY=super-secret\nHARNESS_LITELLM_URL=http://127.0.0.1:4000\n", encoding="utf-8")
    (stack / "litellm.yaml").write_text("model_list: []\n", encoding="utf-8")
    (stack / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    return tmp_path


def _client(tmp_path: Path) -> tuple[TestClient, str]:
    control = ControlPlane(ProjectRegistry(tmp_path / "registry.json"))
    client = TestClient(create_app(control, session_token="ui-test-token"))
    assert client.post("/api/v1/session/bootstrap?token=ui-test-token").status_code == 200
    project = client.post("/api/v1/projects", json={"path": str(_project(tmp_path / "project"))},
                          headers={"Origin": "http://127.0.0.1:8765"}).json()
    return client, project["id"]


def test_ui_requires_a_local_session(tmp_path):
    client = TestClient(create_app(ControlPlane(ProjectRegistry(tmp_path / "registry.json")), session_token="token"))
    assert client.get("/api/v1/projects").status_code == 401


def test_ui_snapshot_masks_secrets_and_edits_with_revision(tmp_path):
    client, pid = _client(tmp_path)
    snapshot = client.get(f"/api/v1/projects/{pid}/snapshot")
    assert snapshot.status_code == 200
    assert snapshot.json()["components"][0]["id"] == "sources"

    settings = client.get(f"/api/v1/projects/{pid}/settings").json()["fields"]
    openai = next(field for field in settings if field["name"] == "OPENAI_API_KEY")
    assert openai["secret"] and openai["configured"] and openai["value"] is None

    document = client.get(f"/api/v1/projects/{pid}/documents/agents").json()
    saved = client.put(f"/api/v1/projects/{pid}/documents/agents", json={
        "content": "# Novas regras\n", "revision": document["revision"],
    }, headers={"Origin": "http://127.0.0.1:8765"})
    assert saved.status_code == 200
    stale = client.put(f"/api/v1/projects/{pid}/documents/agents", json={
        "content": "# conflito\n", "revision": document["revision"],
    }, headers={"Origin": "http://127.0.0.1:8765"})
    assert stale.status_code == 400


def test_ui_plan_and_apply_create_a_job(tmp_path):
    client, pid = _client(tmp_path)
    plan = client.post(f"/api/v1/projects/{pid}/plan", json={}, headers={"Origin": "http://127.0.0.1:8765"})
    assert plan.status_code == 200
    apply = client.post(f"/api/v1/projects/{pid}/apply", json={"planId": plan.json()["planId"]},
                        headers={"Origin": "http://127.0.0.1:8765"})
    assert apply.status_code == 202
    job = client.get(f"/api/v1/jobs/{apply.json()['id']}").json()
    assert job["status"] in {"queued", "running", "completed"}


def test_snapshot_exposes_operational_states_and_guided_plan_is_staged(tmp_path):
    client, pid = _client(tmp_path)
    snapshot = client.get(f"/api/v1/projects/{pid}/snapshot").json()
    gateway = next(item for item in snapshot["components"] if item["id"] == "model-gateway")
    assert gateway["operationalState"] == "inactive"
    assert gateway["recommendedAction"] == "habilitar-bloco"
    assert snapshot["operational"]["inactive"] >= 1
    assert snapshot["blocks"]

    before = (tmp_path / "project/components.yaml").read_text(encoding="utf-8")
    planned = client.post(f"/api/v1/projects/{pid}/plan", json={"intent": "enable-component", "target": "model-gateway"},
                          headers={"Origin": "http://127.0.0.1:8765"})
    assert planned.status_code == 200
    assert planned.json()["specChanges"] == [{"component": "model-gateway", "action": "enable"}]
    assert (tmp_path / "project/components.yaml").read_text(encoding="utf-8") == before


def test_template_preview_and_creation_are_explicit(tmp_path):
    client, pid = _client(tmp_path)
    for template_id in ("essential", "memory", "complete"):
        target = tmp_path / f"created-{template_id}"
        preview = client.post(f"/api/v1/projects/{pid}/templates/{template_id}/preview", json={"path": str(target)},
                              headers={"Origin": "http://127.0.0.1:8765"})
        assert preview.status_code == 200
        assert "components.yaml" in preview.json()["files"]
        created = client.post(f"/api/v1/projects/{pid}/templates/{template_id}/create", json={"path": str(target)},
                              headers={"Origin": "http://127.0.0.1:8765"})
        assert created.status_code == 200
        assert (target / "components.yaml").exists()
        assert (target / "core_lib").is_dir()
        assert (target / "engine/stack").is_dir() is (template_id != "essential")


def test_disable_is_planned_before_components_file_changes(tmp_path):
    client, pid = _client(tmp_path)
    before = (tmp_path / "project/components.yaml").read_text(encoding="utf-8")
    planned = client.post(f"/api/v1/projects/{pid}/plan", json={"intent": "disable-component", "target": "sources"},
                          headers={"Origin": "http://127.0.0.1:8765"})
    assert planned.status_code == 200
    assert any(change["action"] == "disable" for change in planned.json()["specChanges"])
    assert (tmp_path / "project/components.yaml").read_text(encoding="utf-8") == before


def test_topologies_are_versioned_validated_and_planned_without_implicit_apply(tmp_path):
    client, pid = _client(tmp_path)
    headers = {"Origin": "http://127.0.0.1:8765"}
    payload = {
        "id": "perfil-teste", "name": "Perfil de teste", "description": "teste",
        "nodes": [{"componentId": "sources", "position": {"x": 10, "y": 20}, "enabled": True},
                  {"componentId": "model-gateway", "position": {"x": 300, "y": 20}, "enabled": False}],
        "edges": [], "routers": {"model": {"strategy": "simple-shuffle", "fallbacks": {"smart": ["fast"]}}},
    }
    created = client.post(f"/api/v1/projects/{pid}/topologies", json=payload, headers=headers)
    assert created.status_code == 200
    assert created.json()["revision"].startswith("sha256:")
    listed = client.get(f"/api/v1/projects/{pid}/topologies").json()["topologies"]
    assert listed[0]["id"] == "perfil-teste"
    checked = client.post(f"/api/v1/projects/{pid}/topologies/perfil-teste/validate", headers=headers)
    assert checked.status_code == 200 and checked.json()["valid"]
    planned = client.post(f"/api/v1/projects/{pid}/topologies/perfil-teste/plan", headers=headers)
    assert planned.status_code == 200 and planned.json()["topology"]["id"] == "perfil-teste"
    assert (tmp_path / "project/components.yaml").read_text(encoding="utf-8").find("enabled: false") >= 0
    routers = client.get(f"/api/v1/projects/{pid}/routers").json()
    assert routers["memory"]["implemented"] and routers["model"]["implemented"]
    dry_run = client.post(f"/api/v1/projects/{pid}/routers/memory/dry-run", json={"query": "quem chama foo"}, headers=headers)
    assert dry_run.status_code == 200 and dry_run.json()["selected"] == "structural"
    archived = client.post(f"/api/v1/projects/{pid}/topologies/perfil-teste/archive", json={"revision": created.json()["revision"]}, headers=headers)
    assert archived.status_code == 200 and archived.json()["archived"]
