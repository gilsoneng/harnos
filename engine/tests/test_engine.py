import json
from pathlib import Path

from harness import engine
from harness.spec import load_spec

DEMO = Path(__file__).parent.parent / "examples" / "demo-project"


def _copy_spec(tmp_path: Path) -> Path:
    (tmp_path / "components.yaml").write_text(
        (DEMO / "components.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return tmp_path


def test_apply_generates_all_client_configs(tmp_path):
    proj = _copy_spec(tmp_path)
    spec = load_spec(proj / "components.yaml")
    engine.apply(spec, proj, env={})

    assert (proj / "AGENTS.md").exists()
    for rel in (".mcp.json", ".cursor/mcp.json", ".codex/config.toml", "opencode.json"):
        assert (proj / rel).exists(), rel

    claude = json.loads((proj / ".mcp.json").read_text())
    assert "tools-mcp" in claude["mcpServers"]
    assert "memory-mcp" in claude["mcpServers"]
    assert claude["mcpServers"]["tools-mcp"]["command"] == "python"

    opencode = json.loads((proj / "opencode.json").read_text())
    assert opencode["mcp"]["tools-mcp"]["type"] == "local"


def test_apply_is_idempotent(tmp_path):
    proj = _copy_spec(tmp_path)
    spec = load_spec(proj / "components.yaml")
    engine.apply(spec, proj, env={})
    p = engine.plan(spec, proj, env={})
    assert not p.has_changes, p.summary()


def test_drift_detected_when_config_edited(tmp_path):
    proj = _copy_spec(tmp_path)
    spec = load_spec(proj / "components.yaml")
    engine.apply(spec, proj, env={})

    cursor_cfg = proj / ".cursor" / "mcp.json"
    cursor_cfg.write_text('{"mcpServers": {}}', encoding="utf-8")

    p = engine.plan(spec, proj, env={})
    drift = [c for c in p.changes if c.rid == "client:cursor"]
    assert drift and drift[0].action == "update"
    assert "drift" in drift[0].reason


def test_disable_component_removes_it(tmp_path):
    proj = _copy_spec(tmp_path)
    spec = load_spec(proj / "components.yaml")
    engine.apply(spec, proj, env={})
    assert (proj / ".harness" / "mcp" / "memory-mcp.json").exists()

    spec.by_id("memory-mcp").enabled = False
    p = engine.apply(spec, proj, env={})
    assert any(c.rid == "memory-mcp" and c.action == "delete" for c in p.changes)
    assert not (proj / ".harness" / "mcp" / "memory-mcp.json").exists()

    # e sai das configs de cliente
    claude = json.loads((proj / ".mcp.json").read_text())
    assert "memory-mcp" not in claude["mcpServers"]


def test_state_written(tmp_path):
    proj = _copy_spec(tmp_path)
    spec = load_spec(proj / "components.yaml")
    engine.apply(spec, proj, env={})
    state = json.loads((proj / ".harness" / "state.json").read_text())
    assert "tools-mcp" in state["resources"]
    assert state["resources"]["tools-mcp"]["health"] == "ok"
