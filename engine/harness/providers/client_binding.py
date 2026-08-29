"""Provider client_binding: escreve a config MCP no formato de cada cliente.

Este é o "provider por cliente" — resolve o imposto da portabilidade. O engine
cria um client_binding sintético por cliente ativo, agregando todos os mcp_server.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, write_file

# caminho de config de cada cliente (relativo ao projeto)
CLIENT_PATHS = {
    "claude-code": ".mcp.json",
    "cursor": ".cursor/mcp.json",
    "codex": ".codex/config.toml",
    "opencode": "opencode.json",
}

# caminho de config GLOBAL por usuário (relativo ao home). Opt-in via
# HARNESS_CLIENT_SCOPE=global ou HARNESS_CLIENT_GLOBAL=<cliente,cliente>.
# NB: verificar contra a versão vigente de cada cliente antes de confiar.
GLOBAL_CLIENT_PATHS = {
    "claude-code": ".claude.json",
    "cursor": ".cursor/mcp.json",
    "codex": ".codex/config.toml",
    "opencode": ".config/opencode/opencode.json",
}


def _servers(ctx: Ctx) -> list[dict]:
    return sorted(ctx.mcp_servers, key=lambda s: s["id"])


def render_claude_or_cursor(ctx: Ctx) -> str:
    servers = {s["id"]: {"command": s["command"], "args": s["args"]} for s in _servers(ctx)}
    return json.dumps({"mcpServers": servers}, indent=2, ensure_ascii=False)


def render_codex(ctx: Ctx) -> str:
    lines: list[str] = []
    for s in _servers(ctx):
        lines.append(f"[mcp_servers.{s['id']}]")
        lines.append(f"command = {json.dumps(s['command'])}")
        lines.append(f"args = {json.dumps(s['args'])}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_opencode(ctx: Ctx) -> str:
    mcp = {
        s["id"]: {"type": "local", "command": [s["command"], *s["args"]]}
        for s in _servers(ctx)
    }
    return json.dumps({"$schema": "https://opencode.ai/config.json", "mcp": mcp},
                      indent=2, ensure_ascii=False)


RENDERERS = {
    "claude-code": render_claude_or_cursor,
    "cursor": render_claude_or_cursor,
    "codex": render_codex,
    "opencode": render_opencode,
}


class ClientBindingProvider(Provider):
    kind = "client_binding"

    def _is_global(self, client: str | None, ctx: Ctx) -> bool:
        env = ctx.env or {}
        if env.get("HARNESS_CLIENT_SCOPE", "").strip().lower() == "global":
            return True
        names = {c.strip() for c in env.get("HARNESS_CLIENT_GLOBAL", "").split(",") if c.strip()}
        return client in names

    def _path(self, res: Resource, ctx: Ctx) -> Path:
        if self._is_global(res.client, ctx):
            return (Path.home() / GLOBAL_CLIENT_PATHS[res.client]).expanduser()
        return ctx.project_dir / CLIENT_PATHS[res.client]

    def _path_label(self, res: Resource, ctx: Ctx) -> str:
        if self._is_global(res.client, ctx):
            return "~/" + GLOBAL_CLIENT_PATHS[res.client]
        return CLIENT_PATHS[res.client]

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        content = RENDERERS[res.client](ctx)
        scope = "global" if self._is_global(res.client, ctx) else "project"
        return {"client": res.client, "scope": scope,
                "path": self._path_label(res, ctx), "content": content}

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._path(res, ctx)
        if not p.exists():
            return None
        scope = "global" if self._is_global(res.client, ctx) else "project"
        return {"client": res.client, "scope": scope,
                "path": self._path_label(res, ctx),
                "content": p.read_text(encoding="utf-8")}

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._path(res, ctx)
        write_file(p, rendered["content"])
        try:
            shown = str(p.relative_to(ctx.project_dir))
        except ValueError:
            shown = str(p)  # escopo global vive fora do projeto
        return {"path": shown, "scope": rendered.get("scope", "project")}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        p = self._path(res, ctx)
        if p.exists() and p.read_text(encoding="utf-8") == rendered["content"]:
            return "ok"
        return "drift"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        p = self._path(res, ctx)
        if p.exists():
            p.unlink()
