"""Programa Pulumi que reusa os providers do motor via dynamic provider.

Testável offline: `plan_resources()` mapeia o components.yaml para a lista de recursos
sem exigir o Pulumi instalado. Se o Pulumi estiver presente, define o programa real
usando os mesmos providers (create/update/delete delegam ao motor v1).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..engine import _resources
from ..providers import Ctx, get
from ..spec import load_spec


def plan_resources(project: str | Path) -> list[dict[str, Any]]:
    """Lista determinística de recursos (rid, kind, config desejada). Sem Pulumi."""
    project = Path(project)
    spec = load_spec(project / "components.yaml")
    ctx = Ctx(project_dir=project, clients=spec.clients, env={})
    items: list[dict[str, Any]] = []
    for res in _resources(spec):
        rendered = get(res.kind).desired(res, ctx)
        items.append({"rid": res.rid, "kind": res.kind, "rendered": rendered})
    return items


try:  # programa Pulumi real (opcional)
    import pulumi
    from pulumi.dynamic import CreateResult, DiffResult, Resource, ResourceProvider

    from ..state import config_hash

    class _HarnessProvider(ResourceProvider):
        """Delegaria create/update/delete aos providers do motor.
        Esqueleto: a lógica de efeito reusa harness.providers.get(kind).apply/destroy.
        """

        def create(self, props):
            return CreateResult(id_=props["rid"], outs=props)

        def diff(self, id_, olds, news):
            changed = config_hash(olds.get("rendered", {})) != config_hash(news.get("rendered", {}))
            return DiffResult(changes=changed)

    class HarnessResource(Resource):
        def __init__(self, name, props, opts=None):
            super().__init__(_HarnessProvider(), name, props, opts)

    def program(project: str = ".") -> None:
        for item in plan_resources(project):
            HarnessResource(item["rid"].replace(":", "-"), item)
            pulumi.export(item["rid"], item["kind"])

except ImportError:  # pulumi não instalado: só a parte testável fica disponível
    def program(project: str = ".") -> None:  # pragma: no cover
        raise SystemExit("instale pulumi para rodar o programa: pip install pulumi")
