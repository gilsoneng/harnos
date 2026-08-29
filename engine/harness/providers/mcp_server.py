"""Provider mcp_server: registra um servidor MCP.

Para transporte stdio, o servidor é lançado PELO CLIENTE em runtime (padrão MCP);
o engine só valida o comando e registra o manifesto. Para http, o lançamento fica
a cargo de um supervisor externo (fora do escopo v0) e a saúde vem 'pending'.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, split_cmd, write_file


class McpServerProvider(Provider):
    kind = "mcp_server"

    def _manifest(self, res: Resource, ctx: Ctx) -> Path:
        return ctx.project_dir / ".harness" / "mcp" / f"{res.rid}.json"

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module
        cmd = split_cmd(m["start"])
        transport = m.get("transport", "stdio")
        rendered = {
            "command": cmd[0],
            "args": cmd[1:],
            "transport": transport,
            "endpoint": f"{transport}:{res.rid}",
            "healthcheck": m.get("healthcheck"),
        }
        # disponibiliza para os client_binding (ordem topológica garante que roda antes).
        # Idempotente: dedupe por id para que chamadas repetidas de desired() — em status,
        # replan ou promoção — não dupliquem servidores na config de cliente.
        if not any(s["id"] == res.rid for s in ctx.mcp_servers):
            ctx.mcp_servers.append({"id": res.rid, "command": cmd[0],
                                    "args": cmd[1:], "transport": transport})
        return rendered

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._manifest(res, ctx)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._manifest(res, ctx)
        write_file(p, json.dumps(rendered, indent=2, ensure_ascii=False))
        return {"endpoint": rendered["endpoint"], "manifest": str(p.relative_to(ctx.project_dir))}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        # stdio: o cliente lança sob demanda → pronto quando o comando existe.
        return "ok" if rendered["transport"] == "stdio" else "pending-runtime"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        p = self._manifest(res, ctx)
        if p.exists():
            p.unlink()
