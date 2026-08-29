import sys
from pathlib import Path

# a core-lib do demo precisa estar importável
sys.path.insert(0, str(Path(__file__).parent.parent / "examples" / "demo-project"))

from core_lib.memory_router import MemoryRouter, route_kind  # noqa: E402


def test_route_kind_heuristic():
    assert route_kind("quem chama a função word_count") == "structural"
    assert route_kind("qual foi a decisão sobre o vector db") == "wiki"
    assert route_kind("resumo sobre portabilidade") == "semantic"


def test_structural_fallback_finds_symbol(tmp_path: Path):
    (tmp_path / "m.py").write_text(
        "def alpha():\n    return beta()\n\ndef beta():\n    return 1\n", encoding="utf-8")
    r = MemoryRouter(code_root=tmp_path)
    out = r.recall("função alpha", kind="structural")
    assert out["kind"] == "structural"
    assert any("alpha" in x["source"] for x in out["results"])
    assert any("beta" in x["snippet"] for x in out["results"])  # relação de chamada


def test_wiki_fallback_finds_note(tmp_path: Path):
    (tmp_path / "adr.md").write_text("# Decisão\nEscolhemos pgvector como vector db.\n",
                                     encoding="utf-8")
    r = MemoryRouter(vault=tmp_path)
    out = r.recall("decisão vector db", kind="wiki")
    assert out["results"] and "adr.md" == out["results"][0]["source"]


def test_semantic_ranks_relevant_first(tmp_path: Path):
    (tmp_path / "a.md").write_text("harness portátil e interoperabilidade entre clientes",
                                   encoding="utf-8")
    (tmp_path / "b.md").write_text("receita de bolo de cenoura", encoding="utf-8")
    r = MemoryRouter(corpus=tmp_path)
    out = r.recall("portabilidade do harness", kind="semantic")
    assert out["results"][0]["source"] == "a.md"


def test_auto_routing_picks_structural(tmp_path: Path):
    (tmp_path / "m.py").write_text("def foo():\n    return 1\n", encoding="utf-8")
    r = MemoryRouter(code_root=tmp_path, corpus=tmp_path, vault=tmp_path)
    out = r.recall("quem chama foo")
    assert out["kind"] == "structural"
