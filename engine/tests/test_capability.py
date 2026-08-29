"""Testes offline da camada de capacidade (Fase U0 do redesenho do painel)."""
from pathlib import Path

import pytest

from harness.capability import (
    CapabilityCatalog,
    CapabilityError,
    IntentPlanner,
    ReadinessService,
    checkpoint_path,
    load_checkpoint,
    save_checkpoint,
)
from harness.spec import load_spec

ROOT = Path(__file__).parents[2]


def _spec():
    return load_spec(ROOT / "components.yaml")


def test_catalog_carrega_capacidades_e_perfis():
    cat = CapabilityCatalog()
    assert len(cat.list()) >= 1
    assert {p["id"] for p in cat.list_profiles()} >= {"managed", "hybrid", "local-offline"}
    assert cat.get("second-brain")["id"] == "second-brain"


def test_catalog_capacidade_desconhecida():
    with pytest.raises(CapabilityError):
        CapabilityCatalog().get("nao-existe")


def test_planner_expande_dependencias():
    cat = CapabilityCatalog()
    spec = _spec()
    comps = IntentPlanner(cat).required_components(["second-brain"], spec)
    assert "memory-mcp" in comps
    # tudo que a capacidade exige existe no components.yaml
    assert IntentPlanner(cat).missing_from_spec(["second-brain"], spec) == set()


def test_readiness_ready_degraded_blocked():
    cat = CapabilityCatalog()
    spec = _spec()
    svc = ReadinessService(cat)
    needed = sorted(
        c for c in IntentPlanner(cat).required_components(["second-brain"], spec)
        if c in {x.id for x in spec.components}
    )
    ok = {rid: {"health": "ok"} for rid in needed}
    assert svc.evaluate("second-brain", ok, spec).status == "ready"

    degraded = dict(ok); degraded[needed[0]] = {"health": "degraded"}
    r = svc.evaluate("second-brain", degraded, spec)
    assert r.degraded is True and r.status == "ready"

    blocked = dict(ok); blocked[needed[0]] = {"health": "failed"}
    r = svc.evaluate("second-brain", blocked, spec)
    assert r.status == "blocked" and needed[0] in r.blockers


def test_checkpoint_roundtrip_e_corrupt(tmp_path):
    save_checkpoint(tmp_path, {"stage": "preview"})
    assert load_checkpoint(tmp_path)["stage"] == "preview"
    checkpoint_path(tmp_path).write_text("{corrompido", encoding="utf-8")
    assert load_checkpoint(tmp_path) == {}
    assert checkpoint_path(tmp_path).with_suffix(".json.corrupt").exists()
