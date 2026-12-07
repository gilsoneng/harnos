"""Fases 4 a 6: provider 'agent' (só renderização) e componentes declarados desligados."""
import json
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from harness import cli, graph
from harness.providers import REGISTRY
from harness.providers.agent import AgentConfigError, AgentProvider, check_image
from harness.providers.base import Ctx, Resource
from harness.spec import Component, load_spec

ROOT = Path(__file__).resolve().parents[2]
NEW_IDS = ("agent-frontdoor", "agent-worker", "agent-coders", "actuators", "skills-registry",
           "memory-curator", "local-models", "egress-proxy")


def _agent(module, enabled=True, cid="agent-worker"):
    return Component(id=cid, type="agent", module=module, enabled=enabled)


def _render(tmp_path, module, home=None, enabled=True):
    provider = AgentProvider(home=home or tmp_path / "home")
    comp = _agent(module, enabled)
    res = Resource(comp.id, "agent", comp)
    ctx = Ctx(project_dir=tmp_path / "proj", clients=[])
    return provider, res, ctx, provider.desired(res, ctx)


def test_render_tem_regras_fixas(tmp_path):
    _, _, _, rendered = _render(tmp_path, {
        "image": "nousresearch/hermes-agent:0.4.2", "key_name": "worker",
        "mcp_servers": [{"name": "memory", "url": "http://memory:8000/mcp"}]})
    compose = yaml.safe_load(rendered["docker-compose.yml"])
    svc = compose["services"]["agent-worker"]
    assert svc["image"] == "nousresearch/hermes-agent:0.4.2"
    assert svc["profiles"] == ["agentes"]
    assert svc["environment"]["HTTPS_PROXY"] == "http://egress-proxy:3128"
    assert svc["read_only"] is True and svc["cap_drop"] == ["ALL"]
    assert not any("docker.sock" in v for v in svc["volumes"])
    assert any(v.endswith(":/agent/skills:ro") for v in svc["volumes"])
    assert "privileged" not in svc and "network_mode" not in svc
    assert compose["secrets"]["gateway_key"]["file"].endswith("/harnos/keys/worker.key")
    config = json.loads(rendered["agent.json"])
    assert config["gateway"] == {"url": "http://litellm:4000", "model": "smart",
                                 "api_key_file": "/run/secrets/gateway_key"}
    assert config["mcp_servers"][0]["name"] == "memory"
    assert "sk-" not in rendered["agent.json"] + rendered["docker-compose.yml"]


@pytest.mark.parametrize("image", ["", "nousresearch/hermes-agent", "x/y:latest",
                                   "registry:5000/x/y"])
def test_imagem_sem_versao_fixada_e_recusada(image):
    with pytest.raises(AgentConfigError):
        check_image(image)


@pytest.mark.parametrize("image", ["x/y:1.2.3", "registry:5000/x/y:2", "x/y@sha256:abc"])
def test_imagem_com_versao_passa(image):
    assert check_image(image) == image


@pytest.mark.parametrize("volume", ["/var/run/docker.sock:/var/run/docker.sock", "HOME:/h",
                                    "/:/host", "~:/h"])
def test_montagens_proibidas(tmp_path, volume):
    home = tmp_path / "home"
    home.mkdir()
    volume = volume.replace("HOME", str(home))
    with pytest.raises(AgentConfigError, match="proibida"):
        _render(tmp_path, {"image": "x/y:1", "volumes": [volume]}, home=home)


def test_apply_desligado_nao_faz_nada_e_ligado_grava(tmp_path):
    provider, res, ctx, rendered = _render(tmp_path, {"image": "x/y:1"}, enabled=False)
    assert provider.apply(res, rendered, ctx) == {}
    assert not (tmp_path / "proj" / "agents").exists()
    provider, res, ctx, rendered = _render(tmp_path, {"image": "x/y:1"})
    out = provider.apply(res, rendered, ctx)
    assert out["profile"] == "agentes"
    assert provider.read(res, ctx) == rendered  # sem drift logo depois do apply
    assert (tmp_path / "proj" / "agents" / "agent-worker" / "workspace").is_dir()


def test_catalogo_declara_fases_4_a_6_desligadas():
    spec = load_spec(ROOT / "components.yaml")
    by_id = {c.id: c for c in spec.components}
    raw = {c["id"]: c for c in yaml.safe_load((ROOT / "components.yaml").read_text())["components"]}
    for cid in NEW_IDS:
        assert cid in by_id, cid
        assert by_id[cid].enabled is False
        for key in ("role", "provides", "consumes", "alternatives", "disable_impact"):
            assert key in raw[cid], f"{cid} sem {key}"
    assert all(c.type in REGISTRY for c in spec.components)
    assert by_id["agent-worker"].type == "agent"
    assert raw["sandbox"]["tool"].startswith("Docker") and "E2B" in raw["sandbox"]["alternatives"]
    assert graph.validate(spec) == []


def test_ligar_todas_as_fases_mantem_o_grafo_consistente():
    spec = load_spec(ROOT / "components.yaml")
    spec.components = [replace(c, enabled=True) if c.id in NEW_IDS else c
                       for c in spec.components]
    assert graph.validate(spec) == []


def test_plan_lista_desligados(tmp_path, capsys):
    (tmp_path / "components.yaml").write_text(yaml.safe_dump({
        "components": [
            {"id": "lib", "type": "library", "enabled": True, "module": {"import": "x"}},
            {"id": "agent-worker", "type": "agent", "enabled": False,
             "module": {"image": "nousresearch/hermes-agent"}},
        ]}))
    assert cli.main(["--project", str(tmp_path), "plan", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["disabled"] == [{"id": "agent-worker", "kind": "agent"}]
    assert [c["rid"] for c in data["changes"]] == ["lib"]
    assert cli.main(["--project", str(tmp_path), "plan"]) == 0
    assert ". agent-worker (agent)" in capsys.readouterr().out
