"""Carregamento e modelo do components.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Component:
    id: str
    type: str
    enabled: bool = True
    layer: str = ""
    role: str = ""
    tool: str = ""
    essential: bool = False
    provides: list[str] = field(default_factory=list)
    consumes: list[str] = field(default_factory=list)
    module: dict[str, Any] = field(default_factory=dict)
    alternatives: list[str] = field(default_factory=list)
    disable_impact: str = ""

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Component":
        if "id" not in d:
            raise SpecError("componente sem 'id'")
        if "type" not in d:
            raise SpecError(f"componente '{d['id']}' sem 'type'")
        known = {f for f in Component.__dataclass_fields__}
        return Component(**{k: v for k, v in d.items() if k in known})


@dataclass
class Spec:
    harness: dict[str, Any]
    components: list[Component]

    @property
    def clients(self) -> list[str]:
        return list(self.harness.get("clients", []))

    def enabled(self) -> list[Component]:
        return [c for c in self.components if c.enabled]

    def by_id(self, cid: str) -> Component | None:
        return next((c for c in self.components if c.id == cid), None)


class SpecError(Exception):
    pass


def load_spec(path: str | Path) -> Spec:
    p = Path(path)
    if not p.exists():
        raise SpecError(f"components.yaml não encontrado: {p}")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    harness = data.get("harness", {})
    comps = [Component.from_dict(c) for c in data.get("components", [])]
    ids = [c.id for c in comps]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise SpecError(f"ids duplicados: {sorted(dupes)}")
    return Spec(harness=harness, components=comps)
