"""Prova o mecanismo de lançamento gerenciado do provider service (Fase 1),
subindo um HTTP server local de verdade e esperando o healthcheck."""
import socket
from pathlib import Path

from harness.providers import Resource
from harness.providers.base import Ctx
from harness.providers.service import ServiceProvider
from harness.spec import Component


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_service_launches_and_health_ok(tmp_path: Path):
    port = _free_port()
    comp = Component(
        id="fake-svc", type="service",
        module={
            "manage": True,
            "launch": ["python", "-m", "http.server", str(port), "--bind", "127.0.0.1"],
            "url": f"http://127.0.0.1:{port}/",
        },
    )
    prov = ServiceProvider()
    res = Resource("fake-svc", "service", comp)
    ctx = Ctx(project_dir=tmp_path, clients=[], env={"HARNESS_HEALTH_TIMEOUT": "10"})

    rendered = prov.desired(res, ctx)
    outputs = prov.apply(res, rendered, ctx)
    try:
        assert outputs.get("pid")                       # lançou de verdade
        assert prov.healthcheck(res, rendered, outputs, ctx) == "ok"
    finally:
        prov.destroy(res, {"outputs": outputs}, ctx)    # encerra o processo
