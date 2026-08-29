import pytest

from harness import graph
from harness.spec import Component, Spec


def _spec(comps):
    return Spec(harness={"clients": []}, components=comps)


def test_topo_order_provider_before_consumer():
    spec = _spec([
        Component(id="a", type="service", provides=["x"]),
        Component(id="b", type="mcp_server", consumes=["x"]),
    ])
    order = graph.topo_order(spec)
    assert order.index("a") < order.index("b")


def test_missing_provider_is_reported():
    spec = _spec([Component(id="b", type="mcp_server", consumes=["inexistente"])])
    issues = graph.validate(spec)
    assert any("inexistente" in i for i in issues)


def test_cycle_detected():
    spec = _spec([
        Component(id="a", type="service", provides=["x"], consumes=["y"]),
        Component(id="b", type="service", provides=["y"], consumes=["x"]),
    ])
    with pytest.raises(graph.GraphError):
        graph.topo_order(spec)


def test_disabled_component_excluded():
    spec = _spec([
        Component(id="a", type="service", provides=["x"], enabled=False),
        Component(id="b", type="mcp_server", consumes=["x"], enabled=True),
    ])
    # 'a' desabilitado → 'b' consome algo não provido
    issues = graph.validate(spec)
    assert any("b" in i for i in issues)
