"""Fase 4: harness init (scaffold), guardrails e sandbox."""
from pathlib import Path

from harness import engine, graph
from harness.cli import cmd_init
from harness.spec import Component, Spec, load_spec


class _Args:
    def __init__(self, project, template="starter"):
        self.project = str(project)
        self.template = template


def test_init_scaffolds_valid_project(tmp_path: Path):
    dest = tmp_path / "novo"
    assert cmd_init(_Args(dest)) == 0
    assert (dest / "components.yaml").exists()
    assert (dest / "core_lib" / "server.py").exists()
    assert (dest / "core_lib" / "memory.py").exists()
    assert (dest / "stack" / "docker-compose.yml").exists()
    assert (dest / "stack" / ".env.example").exists()
    # o projeto gerado é válido e aplicável
    spec = load_spec(dest / "components.yaml")
    assert graph.validate(spec) == []
    # A suíte unitária valida o scaffold sem depender do Docker; a suíte
    # marcada como integration cobre os serviços gerenciados.
    for component in spec.enabled():
        if component.type == "service":
            component.module["manage"] = False
    engine.apply(spec, dest, env={})
    assert (dest / "AGENTS.md").exists()
    assert (dest / ".mcp.json").exists()


def test_init_refuses_to_overwrite(tmp_path: Path):
    (tmp_path / "components.yaml").write_text("x", encoding="utf-8")
    assert cmd_init(_Args(tmp_path)) == 1


def test_guardrails_and_sandbox_apply(tmp_path: Path):
    spec = Spec(harness={"clients": []}, components=[
        Component(id="guardrails", type="guardrails", provides=["g"],
                  module={"policy": "guardrails.yaml"}),
        Component(id="sandbox", type="sandbox", provides=["s"],
                  module={"runtime": "e2b"}),
    ])
    (tmp_path / "components.yaml").write_text("", encoding="utf-8")  # placeholder
    engine.apply(spec, tmp_path, env={})
    assert (tmp_path / "guardrails.yaml").exists()
    assert (tmp_path / ".harness" / "sandbox" / "sandbox.json").exists()
    st = engine.status(tmp_path)
    assert st["guardrails"]["health"] == "ok"
    assert st["sandbox"]["health"] == "configured"
