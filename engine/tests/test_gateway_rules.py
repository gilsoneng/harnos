"""Fase 2: apelidos, tag 'privado', cache de prefixo, banco do gateway e harness keys."""
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from harness import cli
from harness.keys import GatewayKeys, KeysError, save_key, summarize

STACK = Path(__file__).resolve().parents[1] / "stack"
ALIASES = ("fast", "smart", "embed", "triage", "judge", "long", "batch")


def _render_module():
    spec = importlib.util.spec_from_file_location("render_litellm_config",
                                                  STACK / "render_litellm_config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


render_mod = _render_module()


def _deployment(name, model_var, base_var):
    return {"model_name": name, "litellm_params": {
        "model": f"os.environ/{model_var}", "api_base": f"os.environ/{base_var}", "api_key": "x"}}


# --- litellm.yaml -----------------------------------------------------------------

def test_litellm_yaml_tem_todos_os_apelidos_lidos_do_env():
    cfg = yaml.safe_load((STACK / "litellm.yaml").read_text(encoding="utf-8"))
    names = [d["model_name"] for d in cfg["model_list"]]
    assert sorted(names) == sorted(ALIASES)
    for d in cfg["model_list"]:
        alias = d["model_name"].upper()
        params = d["litellm_params"]
        assert params["model"] == f"os.environ/LITELLM_{alias}_MODEL"
        assert params["api_base"] == f"os.environ/LITELLM_{alias}_API_BASE"
        assert params["api_key"] == f"os.environ/LITELLM_{alias}_API_KEY"
        assert "default" not in (params.get("tags") or [])
    router = cfg["router_settings"]
    assert {"smart": ["fast"]} in router["fallbacks"]
    assert router["enable_tag_filtering"] is True
    assert all(v == ["long"] for fb in router["context_window_fallbacks"] for v in fb.values())


# --- render: tag privado e cache -----------------------------------------------------

def test_render_marca_privado_so_em_deployment_local():
    cfg = {"model_list": [
        _deployment("fast", "F", "FB"), _deployment("smart", "S", "SB"),
        _deployment("embed", "E", "EB"), _deployment("judge", "J", "JB"),
    ]}
    env = {"F": "openai/llama3.2:3b", "FB": "http://127.0.0.1:11434/v1",
           "S": "openai/gpt-5-mini", "SB": "https://api.openai.com/v1",
           "E": "openai/BAAI/bge-m3", "EB": "http://embeddings:80/v1",
           "J": "ollama/gemma3:12b", "JB": ""}
    out = render_mod.render(cfg, env)
    tags = {d["model_name"]: d["litellm_params"].get("tags") for d in out["model_list"]}
    assert tags == {"fast": ["privado"], "smart": None, "embed": ["privado"], "judge": ["privado"]}


def test_render_hosts_extras_e_tags_existentes():
    cfg = {"model_list": [{"model_name": "smart", "litellm_params": {
        "model": "openai/qwen", "api_base": "http://gpu-box.lan:11434/v1", "tags": ["lab"]}}]}
    out = render_mod.render(cfg, {"HARNESS_PRIVATE_HOSTS": "gpu-box.lan"})
    assert out["model_list"][0]["litellm_params"]["tags"] == ["lab", "privado"]
    out = render_mod.render(cfg, {})
    assert out["model_list"][0]["litellm_params"]["tags"] == ["lab"]


def test_render_recusa_tag_default():
    cfg = {"model_list": [{"model_name": "smart", "litellm_params": {
        "model": "openai/gpt", "api_base": "https://api.openai.com/v1", "tags": ["default"]}}]}
    with pytest.raises(ValueError, match="default"):
        render_mod.render(cfg, {})


@pytest.mark.parametrize("model,expected", [
    ("anthropic/claude-sonnet-5", True),
    ("bedrock/anthropic.claude-sonnet-5", True),
    ("vertex_ai/claude-sonnet-5", True),
    ("openai/gpt-5-mini", False),
    ("openai/qwen2.5:14b", False),
])
def test_render_cache_de_prefixo_so_em_anthropic(model, expected):
    cfg = {"model_list": [{"model_name": "smart", "litellm_params": {"model": model}}]}
    params = render_mod.render(cfg, {})["model_list"][0]["litellm_params"]
    assert ("cache_control_injection_points" in params) is expected
    if expected:
        assert params["cache_control_injection_points"] == [{"location": "message", "role": "system"}]
    cfg = {"model_list": [{"model_name": "smart", "litellm_params": {"model": model}}]}
    params = render_mod.render(cfg, {"HARNESS_PROMPT_CACHE": "off"})["model_list"][0]["litellm_params"]
    assert "cache_control_injection_points" not in params


# --- start-litellm.sh ------------------------------------------------------------------

def _run_start(tmp_path: Path, env: dict) -> tuple[subprocess.CompletedProcess, dict]:
    if not shutil.which("sh"):
        pytest.skip("sem sh")
    app, bin_dir = tmp_path / "app", tmp_path / "bin"
    app.mkdir()
    bin_dir.mkdir()
    for name in ("litellm.yaml", "render_litellm_config.py"):
        shutil.copy(STACK / name, app / name)
    rendered = tmp_path / "rendered.yaml"
    script = (STACK / "start-litellm.sh").read_text(encoding="utf-8")
    script = script.replace("/tmp/litellm.rendered.yaml", str(rendered)).replace("/app/", f"{app}/")
    (app / "start.sh").write_text(script, encoding="utf-8")
    (bin_dir / "python").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    (bin_dir / "litellm").write_text(
        '#!/bin/sh\nenv | grep "^LITELLM_.*_MODEL=" | sort\necho "ARGS $*"\n')
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    full = {"PATH": f"{bin_dir}{os.pathsep}/usr/bin:/bin", **env}
    proc = subprocess.run(["sh", str(app / "start.sh")], env=full, capture_output=True, text=True)
    cfg = yaml.safe_load(rendered.read_text(encoding="utf-8")) if rendered.exists() else {}
    return proc, cfg


def test_start_litellm_perfil_local_marca_tudo_privado(tmp_path):
    proc, cfg = _run_start(tmp_path, {
        "HARNESS_MODEL_PROVIDER": "ollama", "OLLAMA_API_BASE": "http://127.0.0.1:11434/v1",
        "OLLAMA_SMART_MODEL": "qwen2.5:14b", "LITELLM_EMBED_API_BASE": "http://127.0.0.1:8081/v1",
        "LITELLM_JUDGE_MODEL": "openai/gemma3:12b"})
    assert proc.returncode == 0, proc.stderr
    assert "LITELLM_TRIAGE_MODEL=openai/llama3.2:3b" in proc.stdout
    assert "LITELLM_JUDGE_MODEL=openai/gemma3:12b" in proc.stdout
    assert "LITELLM_LONG_MODEL=openai/qwen2.5:14b" in proc.stdout
    assert "LITELLM_BATCH_MODEL=openai/qwen2.5:14b" in proc.stdout
    assert f"--config {tmp_path / 'rendered.yaml'}" in proc.stdout
    assert all("privado" in d["litellm_params"]["tags"] for d in cfg["model_list"])


def test_start_litellm_perfil_api_nao_marca_privado(tmp_path):
    proc, cfg = _run_start(tmp_path, {"HARNESS_MODEL_PROVIDER": "openai", "OPENAI_API_KEY": "x"})
    assert proc.returncode == 0, proc.stderr
    assert "sk-" not in proc.stdout
    assert not any(d["litellm_params"].get("tags") for d in cfg["model_list"])


# --- compose ---------------------------------------------------------------------------

def test_compose_tem_banco_do_gateway_sem_porta_publica():
    compose = yaml.safe_load((STACK / "docker-compose.yml").read_text(encoding="utf-8"))
    db = compose["services"]["litellm-db"]
    assert "ports" not in db
    assert "litellm_pgdata" in compose["volumes"]
    litellm = compose["services"]["litellm"]
    assert "@litellm-db:5432/litellm" in litellm["environment"]["DATABASE_URL"]
    assert "litellm-db" in litellm["depends_on"]
    assert any("render_litellm_config.py" in v for v in litellm["volumes"])
    for alias in ("TRIAGE", "JUDGE", "LONG", "BATCH"):
        assert f"LITELLM_{alias}_MODEL" in litellm["environment"]


def test_override_linux_publica_banco_so_no_loopback():
    class ComposeLoader(yaml.SafeLoader):
        pass

    ComposeLoader.add_constructor("!reset", lambda loader, node: None)
    text = (STACK / "docker-compose.linux-local.yml").read_text(encoding="utf-8")
    override = yaml.load(text, Loader=ComposeLoader)  # noqa: S506 (loader seguro + !reset)
    assert override["services"]["litellm-db"]["ports"][0].startswith("127.0.0.1:")
    assert "@127.0.0.1:" in override["services"]["litellm"]["environment"]["DATABASE_URL"]


# --- harness keys ------------------------------------------------------------------------

class FakeGateway:
    def __init__(self):
        self.keys: list[dict] = []
        self.calls: list[tuple[str, str, dict | None]] = []

    def __call__(self, method, url, headers, body):
        assert headers["Authorization"] == "Bearer sk-master"
        payload = json.loads(body) if body else None
        self.calls.append((method, url, payload))
        if url.endswith("/key/generate"):
            secret = f"sk-gerada-{len(self.keys)}"
            self.keys.append({"token": "hash-" + secret, "key_alias": payload["key_alias"],
                              "models": payload["models"], "max_budget": payload["max_budget"],
                              "budget_duration": payload["budget_duration"], "spend": 0.0})
            return 200, json.dumps({"key": secret, "key_alias": payload["key_alias"]}).encode()
        if "/key/list" in url:
            assert "return_full_object=true" in url
            return 200, json.dumps({"keys": self.keys, "total_count": len(self.keys)}).encode()
        return 404, b'{"detail": "nao existe"}'


ENV = {"LITELLM_MASTER_KEY": "sk-master", "HARNESS_KEY_BUDGET_USD": "5",
       "HARNESS_KEY_BUDGET_DURATION": "1d"}


def test_keys_create_envia_teto_e_modelos():
    fake = FakeGateway()
    gw = GatewayKeys(ENV, transport=fake)
    assert gw.create("claude-code") == "sk-gerada-0"
    method, url, payload = fake.calls[-1]
    assert (method, url) == ("POST", "http://127.0.0.1:4000/key/generate")
    assert payload["key_alias"] == "claude-code"
    assert payload["max_budget"] == 5.0 and payload["budget_duration"] == "1d"
    assert set(payload["models"]) == {"fast", "triage", "smart", "judge", "long", "batch", "embed"}
    with pytest.raises(KeysError, match="já existe"):
        gw.create("claude-code")


def test_keys_list_e_info_nao_mostram_token():
    fake = FakeGateway()
    gw = GatewayKeys(ENV, transport=fake)
    for name in ("claude-code", "codex", "painel"):
        gw.create(name)
    keys = gw.list()
    assert [k["key_alias"] for k in keys] == ["claude-code", "codex", "painel"]
    assert all("token" not in k and k["max_budget"] == 5.0 for k in keys)
    assert gw.find("codex")["budget_duration"] == "1d"
    assert gw.find("nao-existe") is None
    assert summarize({"token": "x", "spend": 1}) == {"spend": 1}
    assert summarize({"key_name": "sk-...abcd", "key_alias": "x"}) == {"key_alias": "x"}


def test_keys_sem_master_key_e_erro_http():
    with pytest.raises(KeysError, match="LITELLM_MASTER_KEY"):
        GatewayKeys({})
    gw = GatewayKeys(ENV, transport=lambda *a: (401, b'{"error": "auth"}'))
    with pytest.raises(KeysError, match="HTTP 401"):
        gw.list()


def test_save_key_grava_com_permissao_600(tmp_path):
    path = save_key("painel", "sk-gerada-0", tmp_path / "keys")
    assert path.read_text().strip() == "sk-gerada-0"
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_cli_keys_create_sem_nome_cria_os_tres_e_nao_imprime_chave(tmp_path, monkeypatch, capsys):
    fake = FakeGateway()
    monkeypatch.setattr(cli, "GatewayKeys", lambda env: GatewayKeys({**env, **ENV}, transport=fake))
    project = Path(__file__).resolve().parents[2]
    out_dir = tmp_path / "k"
    assert cli.main(["--project", str(project), "keys", "create", "--dir", str(out_dir)]) == 0
    printed = capsys.readouterr().out
    assert "sk-gerada" not in printed
    assert sorted(p.name for p in out_dir.iterdir()) == ["claude-code.key", "codex.key", "painel.key"]
    assert cli.main(["--project", str(project), "keys", "list"]) == 0
    listed = capsys.readouterr().out
    assert "claude-code" in listed and "de 5.0 por 1d" in listed and "sk-" not in listed
    assert cli.main(["--project", str(project), "keys", "info", "ninguem"]) == 1
