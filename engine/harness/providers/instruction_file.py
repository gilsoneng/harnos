"""Provider instruction_file: renderiza e escreve AGENTS.md (e adaptadores)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, write_file


def _default_content(ctx: Ctx) -> str:
    tools = ", ".join(s["id"] for s in ctx.mcp_servers) or "(nenhuma)"
    return (
        "# AGENTS.md\n\n"
        "Instruções portáteis do harness (geradas pelo `harness apply`).\n\n"
        f"Ferramentas MCP disponíveis: {tools}.\n\n"
        "Regra: prefira as ferramentas do harness; para conhecimento estrutural use o\n"
        "caminho de grafo, semântico o vetorial, e notas o wiki.\n"
    )


class InstructionFileProvider(Provider):
    kind = "instruction_file"

    def _path(self, res: Resource, ctx: Ctx) -> Path:
        m = res.component.module if res.component else {}
        return ctx.project_dir / m.get("path", "AGENTS.md")

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module if res.component else {}
        content = m.get("content") or _default_content(ctx)
        return {"path": m.get("path", "AGENTS.md"), "content": content}

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._path(res, ctx)
        if not p.exists():
            return None
        m = res.component.module if res.component else {}
        return {"path": m.get("path", "AGENTS.md"), "content": p.read_text(encoding="utf-8")}

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._path(res, ctx)
        write_file(p, rendered["content"])
        return {"path": str(p.relative_to(ctx.project_dir))}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        p = self._path(res, ctx)
        if p.exists() and p.read_text(encoding="utf-8") == rendered["content"]:
            return "ok"
        return "drift"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        if res.component is not None:
            p = self._path(res, ctx)
        else:  # componente removido: usa o caminho registrado no state
            rel = (state_entry.get("outputs", {}) or {}).get("path", "AGENTS.md")
            p = ctx.project_dir / rel
        if p.exists():
            p.unlink()
