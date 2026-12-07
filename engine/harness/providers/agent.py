"""Provider agent: renderiza a configuração de um agente em contêiner (não sobe nada).

Lê do componente (module):
    image         imagem com versão fixada (obrigatório; sem tag ou ':latest' é recusado)
    gateway_url   endereço do gateway de modelos (padrão http://litellm:4000)
    model         apelido do gateway que o agente usa (padrão smart)
    key_name      chave virtual criada por `harness keys create NOME` (padrão: id do componente)
    mcp_servers   lista de {name, url} que o agente pode usar
    skills_dir    pasta de skills, montada só leitura (padrão skills)
    command       comando do contêiner (opcional, lista)

Gera em agents/<id>/:
    agent.json            configuração do agente (sem segredo)
    docker-compose.yml    serviço no perfil 'agentes', na rede do harness

Regras fixas: sem soquete do Docker, sem montar o home, sem privilégios, tráfego de saída
pelo egress-proxy (HTTPS_PROXY). A chave entra como secret de arquivo, nunca no YAML.
Para subir (decisão humana): docker compose -f agents/<id>/docker-compose.yml --profile agentes up -d
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .base import Ctx, Provider, Resource, write_file

PROFILE = "agentes"
EGRESS_PROXY = "http://egress-proxy:3128"
DEFAULT_GATEWAY = "http://litellm:4000"
NETWORK = "harnos_default"
FORBIDDEN_MOUNTS = ("docker.sock", "/var/run/docker", "/run/docker")


class AgentConfigError(ValueError):
    pass


def check_image(image: str) -> str:
    image = (image or "").strip()
    if not image:
        raise AgentConfigError("module.image é obrigatório (com versão fixada)")
    if "@sha256:" in image:
        return image
    last = image.split("/")[-1]
    tag = last.rsplit(":", 1)[1] if ":" in last else ""
    if not tag or tag == "latest":
        raise AgentConfigError(f"imagem sem versão fixada: {image} (use nome:versão ou @sha256)")
    return image


def mount_source(volume: str) -> str:
    """Origem de 'origem:destino[:ro|rw]', contando do fim (a origem pode ter ':')."""
    parts = str(volume).split(":")
    if len(parts) > 2 and parts[-1] in ("ro", "rw", "z", "Z"):
        parts = parts[:-1]
    return ":".join(parts[:-1]) if len(parts) > 1 else parts[0]


def check_mount(source: str, home: Path) -> None:
    raw = str(source)
    if any(bad in raw for bad in FORBIDDEN_MOUNTS):
        raise AgentConfigError(f"montagem proibida (soquete do Docker): {raw}")
    if raw in ("~", "~/", "$HOME", "${HOME}"):
        raise AgentConfigError("montagem proibida: pasta home inteira")
    path = Path(raw).expanduser()
    if path.is_absolute():
        resolved = path.resolve()
        if resolved == home.resolve() or home.resolve().is_relative_to(resolved):
            raise AgentConfigError(f"montagem proibida: {raw} contém o home")


class AgentProvider(Provider):
    kind = "agent"

    def __init__(self, home: Path | None = None):
        self.home = home or Path.home()

    def _dir(self, res: Resource, ctx: Ctx) -> Path:
        return ctx.project_dir / "agents" / res.rid

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        comp = res.component
        m = dict(comp.module) if comp else {}
        image = check_image(m.get("image", ""))
        key_name = m.get("key_name") or res.rid
        skills_dir = m.get("skills_dir", "skills")
        agent_dir = self._dir(res, ctx)
        skills_src = Path(skills_dir) if Path(skills_dir).is_absolute() else \
            ctx.project_dir / skills_dir
        volumes = [
            f"{agent_dir / 'agent.json'}:/agent/agent.json:ro",
            f"{skills_src}:/agent/skills:ro",
            f"{agent_dir / 'workspace'}:/agent/workspace",
        ]
        for extra in m.get("volumes") or []:
            volumes.append(str(extra))
        for vol in volumes:
            check_mount(mount_source(vol), self.home)

        config = {
            "id": res.rid,
            "gateway": {"url": m.get("gateway_url", DEFAULT_GATEWAY),
                        "model": m.get("model", "smart"),
                        "api_key_file": "/run/secrets/gateway_key"},
            "mcp_servers": [dict(s) for s in m.get("mcp_servers") or []],
            "skills_dir": "/agent/skills",
            "workspace": "/agent/workspace",
        }
        service: dict[str, Any] = {
            "image": image,
            "profiles": [PROFILE],
            "restart": "unless-stopped",
            "read_only": True,
            "tmpfs": ["/tmp"],
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "environment": {
                "HTTPS_PROXY": EGRESS_PROXY, "HTTP_PROXY": EGRESS_PROXY,
                "NO_PROXY": "litellm,localhost,127.0.0.1",
                "HARNOS_AGENT_CONFIG": "/agent/agent.json",
            },
            "volumes": volumes,
            "secrets": ["gateway_key"],
            "networks": [NETWORK],
        }
        if m.get("command"):
            service["command"] = [str(c) for c in m["command"]]
        compose = {
            "name": "harnos-agentes",
            "services": {res.rid: service},
            "secrets": {"gateway_key": {
                "file": str(Path("~/.config/harnos/keys").expanduser() / f"{key_name}.key")}},
            "networks": {NETWORK: {"external": True}},
        }
        return {
            "agent.json": json.dumps(config, indent=2, ensure_ascii=False) + "\n",
            "docker-compose.yml": "# Gerado pelo harness (provider agent). Não edite à mão.\n"
                                  + yaml.safe_dump(compose, sort_keys=False, allow_unicode=True),
        }

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        folder = self._dir(res, ctx)
        files = {name: folder / name for name in ("agent.json", "docker-compose.yml")}
        if not all(p.exists() for p in files.values()):
            return None
        return {name: p.read_text(encoding="utf-8") for name, p in files.items()}

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        if res.component is not None and not res.component.enabled:
            return {}  # desligado: nada a fazer
        folder = self._dir(res, ctx)
        for name, content in rendered.items():
            write_file(folder / name, content)
        (folder / "workspace").mkdir(parents=True, exist_ok=True)
        return {"dir": str(folder), "profile": PROFILE}

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        return "configured" if outputs else "disabled"

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        folder = self._dir(res, ctx)
        for name in ("agent.json", "docker-compose.yml"):
            (folder / name).unlink(missing_ok=True)
