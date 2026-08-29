"""Provider guardrails: garante um arquivo de política de entrada/saída no projeto."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, write_file

_DEFAULT_POLICY = (
    "# Política de guardrails (gerada). Ajuste conforme necessário.\n"
    "input:\n"
    "  block_secrets: true\n"
    "  max_tokens: 32000\n"
    "output:\n"
    "  require_structured: false\n"
    "  block_pii: true\n"
)


class GuardrailsProvider(Provider):
    kind = "guardrails"

    def _path(self, res: Resource, ctx: Ctx) -> Path:
        m = res.component.module if res.component else {}
        return ctx.project_dir / m.get("policy", "guardrails.yaml")

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module if res.component else {}
        return {"path": m.get("policy", "guardrails.yaml"),
                "content": m.get("content") or _DEFAULT_POLICY}

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._path(res, ctx)
        if not p.exists():
            return None
        m = res.component.module if res.component else {}
        return {"path": m.get("policy", "guardrails.yaml"),
                "content": p.read_text(encoding="utf-8")}

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._path(res, ctx)
        write_file(p, rendered["content"])
        return {"path": str(p.relative_to(ctx.project_dir))}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        p = self._path(res, ctx)
        return "ok" if p.exists() else "missing-policy"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        if res.component is not None:
            p = self._path(res, ctx)
        else:
            rel = (state_entry.get("outputs", {}) or {}).get("path", "guardrails.yaml")
            p = ctx.project_dir / rel
        if p.exists():
            p.unlink()
