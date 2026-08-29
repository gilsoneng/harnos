"""Perfis de topologia editáveis e seguros para o painel local.

O arquivo de topologia é um perfil versionável. Ele descreve a apresentação do
grafo e o estado desejado dos componentes, mas nunca é aplicado implicitamente.
"""
from __future__ import annotations

import re
from typing import Any

from ..spec import Spec


SCHEMA_VERSION = 1


def _component_edges(spec: Spec) -> list[dict[str, str]]:
    providers = {token: component.id for component in spec.components for token in component.provides}
    result: list[dict[str, str]] = []
    for component in spec.components:
        for token in component.consumes:
            provider = providers.get(token) or (token if spec.by_id(token) else None)
            if provider and provider != component.id:
                result.append({"source": provider, "target": component.id, "capability": token})
    return result


def from_spec(spec: Spec, name: str = "topologia-principal") -> dict[str, Any]:
    nodes = []
    for index, component in enumerate(spec.components):
        nodes.append({
            "componentId": component.id,
            "position": {"x": (index % 4) * 240, "y": (index // 4) * 150},
            "group": component.layer or "principal",
            "enabled": component.enabled,
        })
    return {
        "schemaVersion": SCHEMA_VERSION,
        "id": name,
        "name": "Topologia principal",
        "description": "Perfil gerado a partir do components.yaml.",
        "archived": False,
        "nodes": nodes,
        "edges": _component_edges(spec),
        "routers": {"model": {"strategy": "simple-shuffle", "fallbacks": {"smart": ["fast"]}}},
    }


def _safe_id(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-._")
    if not value:
        raise ValueError("Identificador da topologia inválido")
    return value[:80]


def normalize(payload: dict[str, Any], spec: Spec, topology_id: str | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Topologia inválida")
    base = from_spec(spec, topology_id or str(payload.get("id") or "topologia"))
    topology = {**base, **payload}
    topology["schemaVersion"] = SCHEMA_VERSION
    topology["id"] = _safe_id(str(topology_id or topology.get("id") or "topologia"))
    topology["name"] = str(topology.get("name") or topology["id"]).strip()[:120]
    topology["description"] = str(topology.get("description") or "").strip()[:500]
    topology["archived"] = bool(topology.get("archived", False))
    component_ids = {component.id for component in spec.components}
    positions: dict[str, dict[str, Any]] = {}
    for node in topology.get("nodes", []):
        if not isinstance(node, dict):
            continue
        component_id = str(node.get("componentId") or node.get("id") or "")
        if component_id not in component_ids:
            raise ValueError(f"Componente inexistente na topologia: {component_id}")
        position = node.get("position") or {}
        positions[component_id] = {
            "componentId": component_id,
            "position": {"x": float(position.get("x", 0)), "y": float(position.get("y", 0))},
            "group": str(node.get("group") or spec.by_id(component_id).layer or "principal"),
            "enabled": bool(node.get("enabled", spec.by_id(component_id).enabled)),
        }
    for index, component in enumerate(spec.components):
        positions.setdefault(component.id, {
            "componentId": component.id,
            "position": {"x": (index % 4) * 240, "y": (index // 4) * 150},
            "group": component.layer or "principal",
            "enabled": component.enabled,
        })
    topology["nodes"] = list(positions.values())

    valid_edges: list[dict[str, str]] = []
    for edge in topology.get("edges", []):
        if not isinstance(edge, dict):
            continue
        source, target = str(edge.get("source") or ""), str(edge.get("target") or "")
        capability = str(edge.get("capability") or "")
        if capability.lower() in {"dependência", "dependencia"}:
            capability = ""
        if source not in component_ids or target not in component_ids or source == target:
            raise ValueError("Conexão de topologia inválida")
        provider, consumer = spec.by_id(source), spec.by_id(target)
        if not capability and provider and consumer:
            capability = next((token for token in provider.provides if token in consumer.consumes), "")
            if not capability and provider.id in consumer.consumes:
                capability = provider.id
        compatible = (
            capability in (provider.provides if provider else []) and
            capability in (consumer.consumes if consumer else [])
        ) or bool(provider and consumer and capability == provider.id and capability in consumer.consumes)
        if not compatible:
            raise ValueError(f"Conexão incompatível: {source} -> {target} ({capability})")
        valid_edges.append({"source": source, "target": target, "capability": capability})
    topology["edges"] = valid_edges or _component_edges(spec)
    routers = topology.get("routers") if isinstance(topology.get("routers"), dict) else {}
    model_router = routers.get("model") if isinstance(routers.get("model"), dict) else {}
    topology["routers"] = {"model": {
        "strategy": str(model_router.get("strategy") or "simple-shuffle"),
        "fallbacks": model_router.get("fallbacks") if isinstance(model_router.get("fallbacks"), dict) else {"smart": ["fast"]},
    }}
    return topology


def validate(topology: dict[str, Any], spec: Spec) -> list[str]:
    issues: list[str] = []
    components = {component.id: component for component in spec.components}
    nodes = {node["componentId"]: node for node in topology.get("nodes", [])}
    enabled = {cid for cid, node in nodes.items() if node.get("enabled")}
    for component in spec.components:
        if component.essential and component.id not in enabled:
            issues.append(f"{component.id}: componente essencial não pode ser desabilitado")
    providers = {token: component.id for component in spec.components for token in component.provides}
    for cid in sorted(enabled):
        component = components[cid]
        for token in component.consumes:
            provider_id = providers.get(token) or (token if token in components else None)
            if provider_id and provider_id not in enabled:
                issues.append(f"{cid}: dependência {provider_id} precisa estar habilitada")
    graph: dict[str, set[str]] = {cid: set() for cid in enabled}
    for edge in topology.get("edges", []):
        if edge["source"] in enabled and edge["target"] in enabled:
            graph[edge["target"]].add(edge["source"])
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str, path: list[str]) -> None:
        if node in done:
            return
        if node in visiting:
            issues.append("ciclo de dependência: " + " -> ".join(path + [node]))
            return
        visiting.add(node)
        for dependency in graph[node]:
            visit(dependency, path + [node])
        visiting.remove(node)
        done.add(node)

    for node in graph:
        visit(node, [])
    return sorted(set(issues))


def changes(topology: dict[str, Any], spec: Spec) -> list[dict[str, Any]]:
    desired = {node["componentId"]: bool(node.get("enabled")) for node in topology["nodes"]}
    return [
        {"component": component.id, "action": "enable" if desired[component.id] else "disable"}
        for component in spec.components
        if component.enabled != desired[component.id]
    ]
