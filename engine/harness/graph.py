"""Resolução do grafo provides/consumes: validação, ciclos e ordem topológica."""
from __future__ import annotations

from .spec import Component, Spec


class GraphError(Exception):
    pass


def _provider_index(components: list[Component]) -> dict[str, str]:
    """token 'provides' -> id do componente que o oferece."""
    idx: dict[str, str] = {}
    for c in components:
        for token in c.provides:
            idx[token] = c.id
    return idx


def validate(spec: Spec) -> list[str]:
    """Retorna lista de problemas (vazia = ok). Não lança."""
    issues: list[str] = []
    enabled = spec.enabled()
    idx = _provider_index(enabled)
    enabled_ids = {c.id for c in enabled}

    for c in enabled:
        for token in c.consumes:
            # consumo pode ser satisfeito por outro componente OU por um id direto
            if token not in idx and token not in enabled_ids:
                issues.append(
                    f"{c.id}: consome '{token}', mas nenhum componente habilitado o provê"
                )
    try:
        topo_order(spec)
    except GraphError as e:
        issues.append(str(e))
    return issues


def _edges(spec: Spec) -> dict[str, set[str]]:
    """dep[a] = {b, ...}  → a depende de b (b aplica antes de a)."""
    enabled = spec.enabled()
    idx = _provider_index(enabled)
    ids = {c.id for c in enabled}
    dep: dict[str, set[str]] = {c.id: set() for c in enabled}
    for c in enabled:
        for token in c.consumes:
            provider = idx.get(token, token if token in ids else None)
            if provider and provider != c.id:
                dep[c.id].add(provider)
    return dep


def closure(spec: Spec, target: str) -> set[str]:
    """target + todas as suas dependências (upstream), como no `-target` do Terraform."""
    dep = _edges(spec)
    if target not in dep:
        raise GraphError(f"alvo '{target}' não é um componente habilitado")
    seen: set[str] = set()
    stack = [target]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        stack.extend(dep.get(node, ()))
    return seen


def topo_order(spec: Spec) -> list[str]:
    """Ordem de aplicação: dependências antes dos dependentes."""
    dep = _edges(spec)
    order: list[str] = []
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str, path: list[str]) -> None:
        if node in done:
            return
        if node in visiting:
            cycle = " -> ".join(path + [node])
            raise GraphError(f"ciclo de dependência: {cycle}")
        visiting.add(node)
        for d in sorted(dep.get(node, ())):
            visit(d, path + [node])
        visiting.discard(node)
        done.add(node)
        order.append(node)

    for node in sorted(dep):
        visit(node, [])
    return order
