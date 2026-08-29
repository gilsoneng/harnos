"""Camada de capacidade/intenção — Fase U0 do redesenho do painel.

Puro e testável offline: traduz *capacidade* em *componentes* (com dependências),
avalia prontidão a partir de um snapshot de saúde e persiste o checkpoint de
onboarding. Não executa nada — o preview/apply real reusa `engine`/`graph`.

O catálogo runtime é `harness/capabilities.yaml` (cópia empacotada do desenho em
`docs/ux-discovery/05-capability-catalog.yaml`). Mantê-los em sincronia é intencional:
o doc é a fonte de desenho; este é o artefato que o motor carrega.
"""
from __future__ import annotations

import contextlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .spec import Spec


def default_catalog_path() -> Path:
    return Path(__file__).parent / "capabilities.yaml"


class CapabilityError(Exception):
    pass


class CapabilityCatalog:
    """Carrega e consulta o catálogo de capacidades + perfis de provedor."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_catalog_path()
        if not self.path.exists():
            raise CapabilityError(f"catálogo não encontrado: {self.path}")
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        self.raw: dict[str, Any] = data
        self.capabilities: dict[str, dict] = {c["id"]: c for c in data.get("capabilities", [])}
        self.profiles: dict[str, dict] = {p["id"]: p for p in data.get("provider_profiles", [])}

    def list(self) -> list[dict]:
        return list(self.capabilities.values())

    def get(self, capability_id: str) -> dict:
        if capability_id not in self.capabilities:
            raise CapabilityError(f"capacidade desconhecida: {capability_id}")
        return self.capabilities[capability_id]

    def list_profiles(self) -> list[dict]:
        return list(self.profiles.values())

    def get_profile(self, profile_id: str) -> dict:
        if profile_id not in self.profiles:
            raise CapabilityError(f"perfil desconhecido: {profile_id}")
        return self.profiles[profile_id]


def _all_edges(spec: Spec) -> dict[str, set[str]]:
    """dep[a] = {b,...} sobre TODOS os componentes (não só habilitados).

    Usado para expandir a capacidade -> componentes + dependências mesmo quando os
    componentes ainda não foram habilitados no spec.
    """
    provider_idx: dict[str, str] = {}
    for c in spec.components:
        for token in c.provides:
            provider_idx[token] = c.id
    all_ids = {c.id for c in spec.components}
    dep: dict[str, set[str]] = {}
    for c in spec.components:
        deps: set[str] = set()
        for token in c.consumes:
            provider = provider_idx.get(token, token if token in all_ids else None)
            if provider and provider != c.id:
                deps.add(provider)
        dep[c.id] = deps
    return dep


@dataclass
class CapabilityIntent:
    """Intenção declarativa (subconjunto de CapabilityIntent do doc 09)."""
    capabilities: list[str]
    profile: str = "managed"


@dataclass
class ReadinessResult:
    capability_id: str
    status: str                       # ready | blocked
    checks: list[dict] = field(default_factory=list)
    degraded: bool = False
    blockers: list[str] = field(default_factory=list)
    readiness_test: str = ""


class IntentPlanner:
    """Traduz capacidade(s) em conjunto de componentes (com dependências)."""

    def __init__(self, catalog: CapabilityCatalog):
        self.catalog = catalog

    def required_components(self, capability_ids: list[str], spec: Spec) -> set[str]:
        want: set[str] = set()
        for cid in capability_ids:
            cap = self.catalog.get(cid)
            want.update(cap.get("required_components", []))
        return self._with_dependencies(want, spec)

    def optional_components(self, capability_ids: list[str]) -> set[str]:
        opt: set[str] = set()
        for cid in capability_ids:
            opt.update(self.catalog.get(cid).get("optional_components", []))
        return opt

    def _with_dependencies(self, ids: set[str], spec: Spec) -> set[str]:
        dep = _all_edges(spec)
        seen: set[str] = set()
        stack = list(ids)
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            stack.extend(dep.get(node, ()))
        return seen

    def missing_from_spec(self, capability_ids: list[str], spec: Spec) -> set[str]:
        """Componentes que a capacidade exige mas que não existem no components.yaml."""
        known = {c.id for c in spec.components}
        need: set[str] = set()
        for cid in capability_ids:
            need.update(self.catalog.get(cid).get("required_components", []))
        return {rid for rid in need if rid not in known}


class ReadinessService:
    """Avalia se uma capacidade está pronta a partir de um snapshot de saúde.

    O snapshot é `{rid: {"health": "ok|degraded|failed|pending|unknown"}}` — o mesmo
    formato de `engine.status`. Prontidão exige saúde `ok` em todos os componentes
    requeridos; qualquer `degraded` marca a capacidade como degradada (utilizável
    com fallback), não bloqueada.
    """

    def __init__(self, catalog: CapabilityCatalog):
        self.catalog = catalog
        self._planner = IntentPlanner(catalog)

    def evaluate(self, capability_id: str, status: dict[str, dict], spec: Spec) -> ReadinessResult:
        cap = self.catalog.get(capability_id)
        needed = self._planner.required_components([capability_id], spec)
        checks: list[dict] = []
        blockers: list[str] = []
        degraded = False
        for rid in sorted(needed):
            health = str(status.get(rid, {}).get("health", "unknown"))
            ok = health == "ok"
            checks.append({"component": rid, "health": health, "ok": ok})
            if health == "degraded":
                degraded = True
            elif not ok:
                blockers.append(rid)
        return ReadinessResult(
            capability_id=capability_id,
            status="ready" if not blockers else "blocked",
            checks=checks,
            degraded=degraded,
            blockers=blockers,
            readiness_test=str(cap.get("readiness_test", "")),
        )


# --------------------------------------------------------------------------- #
# Checkpoint de onboarding — retomar de onde parou (FR-004/043).
# --------------------------------------------------------------------------- #
def checkpoint_path(project_dir: str | Path) -> Path:
    return Path(project_dir) / ".harness" / "onboarding.json"


def load_checkpoint(project_dir: str | Path) -> dict[str, Any]:
    p = checkpoint_path(project_dir)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        with contextlib.suppress(OSError):
            p.replace(p.with_suffix(".json.corrupt"))
        return {}


def save_checkpoint(project_dir: str | Path, data: dict[str, Any]) -> None:
    p = checkpoint_path(project_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
