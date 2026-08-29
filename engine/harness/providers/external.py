"""Provider external: valida credencial/endpoint de um serviço gerenciado (SaaS)."""
from __future__ import annotations

from typing import Any

from .base import Ctx, Provider, Resource


class ExternalProvider(Provider):
    kind = "external"

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module
        return {"cred_env": m.get("cred_env"), "endpoint": m.get("url")}

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        # externo não tem estado local; comparamos só o desejado
        return self.desired(res, ctx)

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        return {"cred_env": rendered.get("cred_env")}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        env = rendered.get("cred_env")
        if not env:
            return "unknown"
        return "ok" if ctx.env.get(env) else "missing-cred"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        return None
