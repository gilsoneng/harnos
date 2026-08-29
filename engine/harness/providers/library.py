"""Provider library: registra a biblioteca central (código, não serviço).

Não sobe nada em runtime — só marca que a lib está declarada e disponível como
dependência das cascas (mcp_server, cli). Grava um marcador para ser idempotente.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, write_file


class LibraryProvider(Provider):
    kind = "library"

    def _marker(self, res: Resource, ctx: Ctx) -> Path:
        return ctx.project_dir / ".harness" / "lib" / f"{res.rid}.json"

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module if res.component else {}
        return {"import": m.get("import", res.rid)}

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._marker(res, ctx)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._marker(res, ctx)
        write_file(p, json.dumps(rendered, indent=2, ensure_ascii=False))
        return {"import": rendered["import"]}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        return "ok"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        p = self._marker(res, ctx)
        if p.exists():
            p.unlink()
