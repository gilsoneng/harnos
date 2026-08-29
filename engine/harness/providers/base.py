"""Contrato de provider e contexto de execução."""
from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..spec import Component


@dataclass
class Ctx:
    project_dir: Path
    clients: list[str]
    env: dict[str, str] = field(default_factory=dict)
    # preenchido durante o plan, em ordem topológica:
    mcp_servers: list[dict[str, Any]] = field(default_factory=list)
    outputs: dict[str, dict] = field(default_factory=dict)
    # Preenchido pelo reconciliador para que providers ajustem a aplicação de updates.
    apply_action: str = ""


@dataclass
class Resource:
    rid: str            # id único do recurso (ex.: 'tools-mcp' ou 'client:cursor')
    kind: str           # tipo de recurso (== provider)
    component: Component | None = None
    client: str | None = None


class Provider:
    """Interface. desired/read são puras; apply/destroy têm efeito idempotente."""

    kind: str = ""

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        raise NotImplementedError

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        raise NotImplementedError

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        raise NotImplementedError

    def healthcheck(self, res: Resource, rendered: dict, outputs: dict, ctx: Ctx) -> str:
        return "unknown"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        raise NotImplementedError


def split_cmd(start: str) -> list[str]:
    return shlex.split(start)


def write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
