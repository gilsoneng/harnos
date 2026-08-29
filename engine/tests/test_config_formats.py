"""Garante que cada config de cliente gerada é bem-formada no formato certo
(JSON válido; TOML do Codex parseável), reduzindo a chance de o cliente real rejeitar."""
import json
from pathlib import Path

import pytest

from harness import engine
from harness.spec import load_spec

try:
    import tomllib  # py3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = pytest.importorskip("tomli")

DEMO = Path(__file__).parent.parent / "examples" / "demo-project"


@pytest.fixture
def applied(tmp_path: Path) -> Path:
    (tmp_path / "components.yaml").write_text(
        (DEMO / "components.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    spec = load_spec(tmp_path / "components.yaml")
    engine.apply(spec, tmp_path, env={})
    return tmp_path


def test_claude_and_cursor_are_valid_json(applied: Path):
    for rel in (".mcp.json", ".cursor/mcp.json"):
        data = json.loads((applied / rel).read_text())
        assert "tools-mcp" in data["mcpServers"]
        assert isinstance(data["mcpServers"]["tools-mcp"]["args"], list)


def test_codex_config_is_valid_toml(applied: Path):
    data = tomllib.loads((applied / ".codex" / "config.toml").read_text())
    assert "mcp_servers" in data
    assert "tools-mcp" in data["mcp_servers"]
    assert data["mcp_servers"]["tools-mcp"]["command"] == "python"


def test_opencode_schema_shape(applied: Path):
    data = json.loads((applied / "opencode.json").read_text())
    assert data["$schema"].startswith("https://opencode.ai")
    entry = data["mcp"]["tools-mcp"]
    assert entry["type"] == "local"
    assert entry["command"][0] == "python"          # command é array único no opencode
