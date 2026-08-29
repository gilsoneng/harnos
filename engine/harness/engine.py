"""Reconciliador: transforma o components.yaml em realidade (plan/apply/destroy)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import graph, providers
from .providers import Ctx, Resource
from .spec import Spec
from .state import config_hash, load_state, save_state, state_lock


@dataclass
class Change:
    action: str          # create | update | delete | noop
    rid: str
    kind: str
    reason: str = ""
    health: str = ""


@dataclass
class Plan:
    changes: list[Change] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return any(c.action != "noop" for c in self.changes)

    def summary(self) -> str:
        n = {a: 0 for a in ("create", "update", "delete", "noop")}
        for c in self.changes:
            n[c.action] += 1
        return (f"+{n['create']} criar  ~{n['update']} atualizar  "
                f"-{n['delete']} remover  ={n['noop']} inalterado")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _resources(spec: Spec) -> list[Resource]:
    order = graph.topo_order(spec)
    by_id = {c.id: c for c in spec.enabled()}
    res = [Resource(cid, by_id[cid].type, by_id[cid]) for cid in order]
    for client in spec.clients:
        res.append(Resource(f"client:{client}", "client_binding", None, client))
    return res


def reconcile(spec: Spec, project_dir: str | Path, *, execute: bool,
              env: dict[str, str] | None = None, target: str | None = None,
              on_event: Callable[[dict[str, Any]], None] | None = None) -> Plan:
    project_dir = Path(project_dir)
    ctx = Ctx(project_dir=project_dir, clients=spec.clients, env=dict(env or os.environ))
    state = load_state(project_dir)
    prev_res: dict[str, Any] = state.get("resources", {})
    new_res: dict[str, Any] = {}
    plan = Plan()
    desired_ids: set[str] = set()

    # --target: restringe ao componente e suas dependências (fecho upstream);
    # client_binding entram sempre para manter as configs de cliente coerentes.
    keep = graph.closure(spec, target) if target else None

    def _persist() -> None:
        # Persiste o que já foi aplicado + carrega o state anterior dos recursos
        # ainda não processados, para um apply interrompido nunca perder o rastro.
        if not execute:
            return
        merged = dict(new_res)
        for rid in desired_ids:
            if rid not in merged and rid in prev_res:
                merged[rid] = prev_res[rid]
        save_state(project_dir, {"version": state.get("version", 1), "resources": merged})

    try:
        for res in _resources(spec):
            prov = providers.get(res.kind)
            rendered = prov.desired(res, ctx)      # popula ctx.mcp_servers p/ client_binding
            h = config_hash(rendered)
            desired_ids.add(res.rid)
            if keep is not None and res.kind != "client_binding" and res.rid not in keep:
                # fora do alvo: mantém o state anterior intacto e não toca no recurso
                if res.rid in prev_res:
                    new_res[res.rid] = prev_res[res.rid]
                continue
            prev = prev_res.get(res.rid)
            actual = prov.read(res, ctx)
            actual_h = config_hash(actual) if actual is not None else None

            reason = ""
            if prev is None:
                action = "create"
            elif prev.get("config_hash") != h:
                action, reason = "update", "spec mudou"
            elif actual is None:
                action, reason = "update", "ausente no disco"
            elif actual_h != h:
                action, reason = "update", "drift (editado fora)"
            else:
                action = "noop"

            health = prev.get("health", "") if prev else ""
            if on_event:
                on_event({"type": "resource", "resource": res.rid, "action": action,
                          "phase": "planned"})
            if execute and action in ("create", "update"):
                ctx.apply_action = action
                if on_event:
                    on_event({"type": "resource", "resource": res.rid, "action": action,
                              "phase": "applying"})
                try:
                    outputs = prov.apply(res, rendered, ctx)
                    health = prov.healthcheck(res, rendered, outputs, ctx)
                except Exception as exc:  # noqa: BLE001 — registra a falha no state e reergue
                    new_res[res.rid] = {"type": res.kind, "config_hash": h, "outputs": {},
                                        "health": "failed", "error": str(exc),
                                        "last_applied": _now()}
                    if on_event:
                        on_event({"type": "resource", "resource": res.rid, "action": action,
                                  "phase": "failed", "health": "failed"})
                    raise
                new_res[res.rid] = {"type": res.kind, "config_hash": h, "outputs": outputs,
                                    "health": health, "last_applied": _now()}
            elif action == "noop" and prev is not None:
                if execute:
                    health = prov.healthcheck(res, rendered, prev.get("outputs", {}), ctx)
                    new_res[res.rid] = {**prev, "health": health}
                else:
                    new_res[res.rid] = prev
            plan.changes.append(Change(action, res.rid, res.kind, reason, health))
            if execute and on_event:
                on_event({"type": "resource", "resource": res.rid, "action": action,
                          "phase": "completed", "health": health})

        # remoções: no state mas fora do desejado (respeita --target)
        for rid, entry in prev_res.items():
            if rid in desired_ids:
                continue
            if keep is not None and rid not in keep:
                new_res[rid] = entry
                continue
            kind = entry.get("type", "")
            client = rid.split("client:", 1)[1] if rid.startswith("client:") else None
            res = Resource(rid, kind, spec.by_id(rid), client)
            plan.changes.append(Change("delete", rid, kind, "não está mais no desejado"))
            if execute:
                try:
                    providers.get(kind).destroy(res, entry, ctx)
                except KeyError:
                    pass
                if on_event:
                    on_event({"type": "resource", "resource": rid, "action": "delete",
                              "phase": "completed"})
    finally:
        _persist()
    return plan


def plan(spec: Spec, project_dir: str | Path, **kw) -> Plan:
    return reconcile(spec, project_dir, execute=False, **kw)


def apply(spec: Spec, project_dir: str | Path, *, lock: bool = True, **kw) -> Plan:
    # Lock de state: dois apply concorrentes no mesmo projeto corromperiam o
    # state.json. Serializa a escrita; `lock=False` (ou HARNESS_NO_LOCK=1) desativa.
    if lock:
        with state_lock(project_dir):
            return reconcile(spec, project_dir, execute=True, **kw)
    return reconcile(spec, project_dir, execute=True, **kw)


def status(project_dir: str | Path, spec: Spec | None = None,
           env: dict[str, str] | None = None) -> dict[str, Any]:
    resources = load_state(project_dir).get("resources", {})
    if spec is None:
        return resources
    ctx = Ctx(Path(project_dir), spec.clients, dict(env or os.environ))
    live = {rid: dict(entry) for rid, entry in resources.items()}
    for res in _resources(spec):
        if res.rid not in live:
            continue
        prov = providers.get(res.kind)
        rendered = prov.desired(res, ctx)
        live[res.rid]["health"] = prov.healthcheck(
            res, rendered, live[res.rid].get("outputs", {}), ctx
        )
    return live


def operate_service(spec: Spec, project_dir: str | Path, component_id: str, action: str,
                    env: dict[str, str] | None = None) -> dict[str, Any]:
    """Executa uma ação operacional sem alterar o components.yaml desejado."""
    component = spec.by_id(component_id)
    if component is None or component.type != "service":
        raise ValueError(f"componente de serviço inválido: {component_id}")
    provider = providers.get("service")
    if not hasattr(provider, "operate"):
        raise ValueError("provider não suporta operações")
    ctx = Ctx(Path(project_dir), spec.clients, dict(env or os.environ))
    resource = Resource(component_id, "service", component)
    rendered = provider.desired(resource, ctx)
    result = provider.operate(resource, rendered, ctx, action)  # type: ignore[attr-defined]
    health = provider.healthcheck(resource, rendered, result, ctx)
    state = load_state(project_dir)
    entry = state.get("resources", {}).get(component_id)
    if entry:
        entry["health"] = health
        state["resources"][component_id] = entry
        save_state(project_dir, state)
    return {"action": action, "component": component_id, "health": health, **result}
