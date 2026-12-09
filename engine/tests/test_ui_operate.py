"""Painel de operação: quadro, despachante, modelos e custos, agentes (API)."""
import time
from pathlib import Path

from fastapi.testclient import TestClient

from harness.dispatcher import Dispatcher, ExecResult, Executor
from harness.ui.app import create_app
from harness.ui.operate import Operate
from harness.ui.service import ControlPlane, ProjectRegistry

ORIGIN = {"Origin": "http://127.0.0.1:8765"}


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "components.yaml").write_text("""
harness:
  name: ops-test
  clients: []
components:
  - id: sources
    type: external
    enabled: true
    provides: [sources]
    consumes: []
    module: {}
  - id: agent-worker
    layer: agentes
    role: Agente residente
    type: agent
    enabled: false
    provides: [agent-worker]
    consumes: [egress-proxy]
    module: {image: nousresearch/hermes-agent}
    disable_impact: "Sem agente residente."
  - id: egress-proxy
    layer: agentes
    type: external
    enabled: false
    provides: [egress-proxy]
    consumes: []
    module: {}
""".lstrip(), encoding="utf-8")
    stack = root / "engine/stack"
    stack.mkdir(parents=True)
    (stack / ".env").write_text("LITELLM_MASTER_KEY=sk-master-secreta\n", encoding="utf-8")
    (stack / "litellm.yaml").write_text(
        "model_list:\n  - model_name: fast\n    litellm_params: {model: os.environ/X}\n",
        encoding="utf-8")
    return root


class FakeProcess:
    def __init__(self):
        self.running = False
        self.calls = []

    @staticmethod
    def systemd_installed():
        return False

    def state(self, root):
        return {"running": self.running, "mode": "processo", "pid": 123 if self.running else None}

    def start(self, root, interval=60):
        self.calls.append(("start", interval))
        self.running = True
        return self.state(root)

    def stop(self, root):
        self.calls.append(("stop",))
        self.running = False
        return self.state(root)

    def stop_all(self):
        self.running = False


class FakeClaude(Executor):
    name = "claude-code"

    def __init__(self):
        self.calls = 0

    def run(self, card, pasta, budget_usd):
        self.calls += 1
        return ExecResult(0, cost_usd=0.07, session_id="s", summary="ok")


def _client(tmp_path, http=None):
    control = ControlPlane(ProjectRegistry(tmp_path / "registry.json"))
    process, claude = FakeProcess(), FakeClaude()
    ops = Operate(control, process=process,
                  dispatcher_factory=lambda root: Dispatcher(root, executors={"claude-code": claude}),
                  http=http or (lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))))
    client = TestClient(create_app(control, session_token="t", operate=ops))
    assert client.post("/api/v1/session/bootstrap?token=t").status_code == 200
    pid = client.post("/api/v1/projects", json={"path": str(_project(tmp_path / "proj"))},
                      headers=ORIGIN).json()["id"]
    return client, pid, process, claude


def _wait_job(client, job):
    for _ in range(100):
        state = client.get(f"/api/v1/jobs/{job['id']}").json()
        if state["status"] in ("completed", "failed"):
            return state
        time.sleep(0.02)
    raise AssertionError("job não terminou")


def test_criar_cartao_aprovar_executar_e_ver_custo(tmp_path):
    client, pid, _, claude = _client(tmp_path)
    base = f"/api/v1/projects/{pid}"
    card = client.post(f"{base}/tasks", headers=ORIGIN, json={
        "titulo": "Resumo", "objetivo": "resumir", "pronto_quando": "resumo.md existe\ncita tudo",
        "teto_usd": "0.5", "requer_aprovacao": True}).json()
    assert card["id"] == "T0001" and card["pronto_quando"] == ["resumo.md existe", "cita tudo"]

    # passo sem confirmação é recusado; com confirmação segura o cartão
    assert client.post(f"{base}/dispatcher/step", headers=ORIGIN, json={}).status_code == 400
    job = client.post(f"{base}/dispatcher/step", headers=ORIGIN, json={"confirm": True}).json()
    assert _wait_job(client, job)["status"] == "completed"
    assert client.get(f"{base}/ops/summary").json()["approvals"] == 1
    assert [c["id"] for c in client.get(f"{base}/tasks?status=aguardando-aprovacao").json()["cards"]] == ["T0001"]

    assert client.post(f"{base}/tasks/T0001/approve", headers=ORIGIN).json()["status"] == "pronto"
    job = client.post(f"{base}/dispatcher/step", headers=ORIGIN, json={"confirm": True}).json()
    assert _wait_job(client, job)["result"]["action"] == "executed"
    detail = client.get(f"{base}/tasks/T0001").json()
    assert detail["status"] == "feito" and detail["custo_usd"] == 0.07
    assert detail["execucoes"][0]["custo_usd"] == 0.07 and claude.calls == 1
    runs = client.get(f"{base}/dispatcher").json()["runs"]
    assert runs[0]["cartao"] == "T0001" and runs[0]["codigo_saida"] == 0


def test_cancelar_reabrir_e_acao_invalida(tmp_path):
    client, pid, _, _ = _client(tmp_path)
    base = f"/api/v1/projects/{pid}"
    client.post(f"{base}/tasks", headers=ORIGIN, json={"titulo": "x"})
    assert client.post(f"{base}/tasks/T0001/retry", headers=ORIGIN).status_code == 400
    assert client.post(f"{base}/tasks/T0001/cancel", headers=ORIGIN).json()["status"] == "cancelado"
    assert client.post(f"{base}/tasks/T0001/apagar", headers=ORIGIN).status_code == 404
    assert client.post(f"{base}/tasks", headers=ORIGIN, json={}).status_code == 400


def test_despachante_liga_so_com_confirmacao_e_desliga(tmp_path):
    client, pid, process, _ = _client(tmp_path)
    base = f"/api/v1/projects/{pid}"
    assert client.post(f"{base}/dispatcher/start", headers=ORIGIN, json={}).status_code == 400
    state = client.post(f"{base}/dispatcher/start", headers=ORIGIN,
                        json={"confirm": True, "intervalo": 30}).json()
    assert state["running"] and process.calls == [("start", 30)]
    assert client.post(f"{base}/dispatcher/stop", headers=ORIGIN).json()["running"] is False
    (tmp_path / "proj/ledger").mkdir(parents=True, exist_ok=True)
    (tmp_path / "proj/ledger/agenda.yaml").write_text(
        "entradas:\n  - {id: diario, cron: '0 7 * * *', cartao: {titulo: Dia}}\n")
    agenda = client.get(f"{base}/dispatcher").json()["agenda"]
    assert agenda[0]["id"] == "diario" and agenda[0]["proxima"]


def test_modelos_offline_le_yaml_e_online_le_gateway_sem_mostrar_chave(tmp_path):
    client, pid, _, _ = _client(tmp_path)
    data = client.get(f"/api/v1/projects/{pid}/models").json()
    assert data["gatewayNoAr"] is False and data["apelidos"][0]["apelido"] == "fast"

    def http(method, url, token, body=None, timeout=120):
        if url.endswith("/model/info"):
            return {"data": [{"model_name": "fast", "litellm_params": {
                "model": "openai/llama3.2:3b", "tags": ["privado"]}}]}
        if url.endswith("/v1/chat/completions"):
            assert body["model"] == "fast" and body["max_tokens"] == 64
            return {"model": "fast", "choices": [{"message": {"content": "ok"}}]}
        raise OSError("?")

    client, pid, _, _ = _client(tmp_path / "online", http=http)
    data = client.get(f"/api/v1/projects/{pid}/models").json()
    assert data["apelidos"] == [{"apelido": "fast", "modelo": "openai/llama3.2:3b",
                                 "local": True, "tags": ["privado"]}]
    assert "sk-master-secreta" not in str(data)
    base = f"/api/v1/projects/{pid}/models/fast/test"
    assert client.post(base, headers=ORIGIN, json={}).status_code == 400
    result = client.post(base, headers=ORIGIN, json={"confirm": True}).json()
    assert result["resposta"] == "ok" and "sk-" not in str(result)


def test_agentes_mostram_o_que_falta(tmp_path):
    client, pid, _, _ = _client(tmp_path)
    agents = {a["id"]: a for a in client.get(f"/api/v1/projects/{pid}/agents").json()["agentes"]}
    worker = agents["agent-worker"]
    assert worker["estado"] == "desligado"
    assert "ligar 'egress-proxy'" in worker["falta"]
    assert any("versão" in item for item in worker["falta"])
    assert agents["egress-proxy"]["estado"] == "desligado"


def test_rotas_novas_exigem_sessao_e_origem(tmp_path):
    client, pid, _, _ = _client(tmp_path)
    assert client.post(f"/api/v1/projects/{pid}/tasks", json={"titulo": "x"}).status_code == 403
    anon = TestClient(client.app)
    assert anon.get(f"/api/v1/projects/{pid}/tasks").status_code == 401
