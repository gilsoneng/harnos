"""Testes offline das Frentes B/C: lock de state e escopo global de cliente.

Rodam na suíte padrão (não marcados como integration).
"""
import os
from pathlib import Path

import pytest

from harness.providers.base import Ctx, Resource
from harness.providers.client_binding import ClientBindingProvider, GLOBAL_CLIENT_PATHS
from harness.state import StateLockError, lock_path, state_lock


def test_state_lock_conflito_e_liberacao(tmp_path):
    with state_lock(tmp_path):
        assert lock_path(tmp_path).exists()
        with pytest.raises(StateLockError):
            with state_lock(tmp_path, timeout=0):
                pass
    assert not lock_path(tmp_path).exists()
    with state_lock(tmp_path):  # reacquire depois de liberar
        pass


def test_state_lock_bypass(monkeypatch, tmp_path):
    monkeypatch.setenv("HARNESS_NO_LOCK", "1")
    with state_lock(tmp_path):
        assert not lock_path(tmp_path).exists()


def test_state_lock_stale_removido(tmp_path):
    lp = lock_path(tmp_path)
    lp.parent.mkdir(parents=True, exist_ok=True)
    lp.write_text("999999 1\n")
    old = lp.stat().st_mtime
    os.utime(lp, (old - 7200, old - 7200))  # 2h atrás
    with state_lock(tmp_path, stale_after=3600):
        pass  # deve tomar o lock removendo o obsoleto


def _ctx(project, env):
    return Ctx(project_dir=Path(project), clients=["cursor"], env=env)


def test_client_binding_escopo_projeto(tmp_path):
    prov = ClientBindingProvider()
    res = Resource("client:cursor", "client_binding", None, "cursor")
    c = _ctx(tmp_path, {})
    assert prov.desired(res, c)["scope"] == "project"
    assert prov._path(res, c) == Path(tmp_path) / ".cursor/mcp.json"


def test_client_binding_escopo_global(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    prov = ClientBindingProvider()
    res = Resource("client:claude-code", "client_binding", None, "claude-code")
    c = _ctx(tmp_path, {"HARNESS_CLIENT_SCOPE": "global"})
    rendered = prov.desired(res, c)
    assert rendered["scope"] == "global"
    out = prov.apply(res, rendered, c)
    gp = home / GLOBAL_CLIENT_PATHS["claude-code"]
    assert gp.exists()
    assert out["scope"] == "global"
    assert prov.healthcheck(res, rendered, out, c) == "ok"


def test_client_binding_global_seletivo(tmp_path):
    prov = ClientBindingProvider()
    c = _ctx(tmp_path, {"HARNESS_CLIENT_GLOBAL": "cursor"})
    assert prov._is_global("cursor", c)
    assert not prov._is_global("codex", c)
