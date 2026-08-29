"""Fase 5: o leitor plan_resources mapeia o components.yaml para recursos (sem Pulumi)."""
from pathlib import Path

from harness.promote.pulumi_program import plan_resources

DEMO = Path(__file__).parent.parent / "examples" / "demo-project"


def test_plan_resources_from_demo(tmp_path):
    (tmp_path / "components.yaml").write_text(
        (DEMO / "components.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    items = plan_resources(tmp_path)
    rids = {i["rid"] for i in items}
    assert "tools-mcp" in rids
    assert "client:cursor" in rids
    # client binding renderizou os servidores mcp
    cb = next(i for i in items if i["rid"] == "client:cursor")
    assert "tools-mcp" in cb["rendered"]["content"]
