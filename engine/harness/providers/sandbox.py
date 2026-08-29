"""Provider sandbox: registra o runtime de isolamento de execução (E2B/Modal/Docker)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, write_file


class SandboxProvider(Provider):
    kind = "sandbox"

    def _marker(self, res: Resource, ctx: Ctx) -> Path:
        return ctx.project_dir / ".harness" / "sandbox" / f"{res.rid}.json"

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module if res.component else {}
        return {"runtime": m.get("runtime", "e2b"), "image": m.get("image")}

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._marker(res, ctx)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._marker(res, ctx)
        write_file(p, json.dumps(rendered, indent=2, ensure_ascii=False))
        return {"runtime": rendered["runtime"]}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        return "configured"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        p = self._marker(res, ctx)
        if p.exists():
            p.unlink()
