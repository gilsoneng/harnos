from pathlib import Path
from types import SimpleNamespace

from harness.doctor import load_env_file, required_env_for_module, run_doctor
from harness.providers.base import Ctx, Resource
from harness.providers.service import ServiceProvider
from harness.spec import Component, Spec


def _compose_component(tmp_path: Path) -> Component:
    (tmp_path / "compose.yml").write_text("services: {demo: {image: busybox:1.36}}", encoding="utf-8")
    return Component(id="demo", type="service", module={
        "driver": "compose", "manage": True, "file": "compose.yml",
        "service": "demo", "url": "http://127.0.0.1:9999/health",
        "required_env": ["DEMO_SECRET"],
    })


def test_compose_provider_starts_and_stops_without_persisting_secret(tmp_path, monkeypatch):
    component = _compose_component(tmp_path)
    provider = ServiceProvider()
    resource = Resource("demo", "service", component)
    context = Ctx(tmp_path, [], {"DEMO_SECRET": "super-secret"})
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("harness.providers.service.subprocess.run", fake_run)
    monkeypatch.setattr("harness.providers.service._ping", lambda *_: True)
    rendered = provider.desired(resource, context)
    outputs = provider.apply(resource, rendered, context)
    manifest = (tmp_path / ".harness/services/demo.json").read_text(encoding="utf-8")
    provider.destroy(resource, {"outputs": outputs}, context)

    assert "up" in calls[0] and "-d" in calls[0] and "demo" == calls[0][-1]
    assert "stop" in calls[1]
    assert "super-secret" not in manifest


def test_env_parser_and_doctor_report_missing_secret(tmp_path, monkeypatch):
    (tmp_path / "stack").mkdir()
    (tmp_path / "stack/.env").write_text("PRESENT=value\n", encoding="utf-8")
    assert load_env_file(tmp_path / "stack/.env") == {"PRESENT": "value"}
    component = Component(id="demo", type="service", module={"required_env": ["MISSING"]})
    spec = Spec({"clients": []}, [component])
    monkeypatch.setattr("harness.doctor.shutil.which", lambda _: None)
    checks = run_doctor(spec, tmp_path, {})
    secrets = next(check for check in checks if check.name == "segredos")
    assert secrets.status == "fail" and "MISSING" in secrets.detail


def test_doctor_rejects_placeholder_secret(tmp_path, monkeypatch):
    component = Component(id="demo", type="service", module={"required_env": ["TOKEN"]})
    spec = Spec({"clients": []}, [component])
    monkeypatch.setattr("harness.doctor.shutil.which", lambda _: None)
    checks = run_doctor(spec, tmp_path, {"TOKEN": "change-me-token"})
    secrets = next(check for check in checks if check.name == "segredos")
    assert secrets.status == "fail"


def test_provider_requirements_switch_between_openai_and_foundry():
    module = {
        "required_env": ["LITELLM_MASTER_KEY"],
        "provider_required_env": {
            "openai": ["OPENAI_API_KEY"],
            "foundry": ["FOUNDRY_API_KEY", "FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_EMBED_MODEL"],
        },
    }
    assert required_env_for_module(module, {"HARNESS_MODEL_PROVIDER": "openai"}) == [
        "LITELLM_MASTER_KEY", "OPENAI_API_KEY"
    ]
    assert required_env_for_module(module, {"HARNESS_MODEL_PROVIDER": "foundry"}) == [
        "LITELLM_MASTER_KEY", "FOUNDRY_API_KEY", "FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_EMBED_MODEL"
    ]


def test_compose_service_operations_and_safe_input_fingerprints(tmp_path, monkeypatch):
    component = _compose_component(tmp_path)
    (tmp_path / ".env").write_text("DEMO_SECRET=super-secret\n", encoding="utf-8")
    component.module["env_file"] = ".env"
    provider = ServiceProvider()
    resource = Resource("demo", "service", component)
    context = Ctx(tmp_path, [], {"DEMO_SECRET": "super-secret"})
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="safe log output", stderr="")

    monkeypatch.setattr("harness.providers.service.subprocess.run", fake_run)
    monkeypatch.setattr("harness.providers.service._ping", lambda *_: True)
    rendered = provider.desired(resource, context)
    assert "super-secret" not in str(rendered["env_input"])
    provider.operate(resource, rendered, context, "restart")
    logs = provider.logs(resource, rendered, context, tail=5)

    assert "restart" in calls[0]
    assert "logs" in calls[1] and "--tail" in calls[1]
    assert logs == "safe log output"


def test_compose_override_files_parsing(tmp_path):
    from harness.doctor import compose_override_files

    assert compose_override_files({}, tmp_path) == []
    files = compose_override_files(
        {"HARNESS_COMPOSE_OVERRIDES": " a.yml ; /abs/b.yml,, "}, tmp_path)
    assert files == [tmp_path / "a.yml", Path("/abs/b.yml")]


def test_compose_cmd_adds_overrides_and_fails_when_missing(tmp_path):
    component = _compose_component(tmp_path)
    (tmp_path / "linux.yml").write_text("services: {}", encoding="utf-8")
    provider = ServiceProvider()
    resource = Resource("demo", "service", component)
    context = Ctx(tmp_path, [], {"HARNESS_COMPOSE_OVERRIDES": "linux.yml"})
    rendered = provider.desired(resource, context)
    cmd = provider._compose_cmd(rendered, context, "up")
    files = [cmd[i + 1] for i, part in enumerate(cmd) if part == "-f"]
    assert files == [str(tmp_path / "compose.yml"), str(tmp_path / "linux.yml")]

    context.env["HARNESS_COMPOSE_OVERRIDES"] = "ausente.yml"
    try:
        provider._compose_cmd(rendered, context, "up")
    except RuntimeError as exc:
        assert "ausente.yml" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("esperava RuntimeError para sobreposição ausente")


def test_compose_cmd_without_overrides_is_unchanged(tmp_path):
    component = _compose_component(tmp_path)
    provider = ServiceProvider()
    resource = Resource("demo", "service", component)
    context = Ctx(tmp_path, [], {})
    cmd = provider._compose_cmd(provider.desired(resource, context), context, "up")
    assert cmd.count("-f") == 1


def test_doctor_checks_compose_override_files(tmp_path, monkeypatch):
    component = _compose_component(tmp_path)
    spec = Spec({"clients": []}, [component])
    monkeypatch.setattr("harness.doctor.shutil.which", lambda _: None)
    checks = run_doctor(spec, tmp_path, {"DEMO_SECRET": "x" * 20,
                                         "HARNESS_COMPOSE_OVERRIDES": "linux.yml"})
    override = next(check for check in checks if check.name == "compose:linux.yml")
    assert override.status == "fail"
