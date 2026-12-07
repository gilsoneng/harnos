"""Gera a configuração final do LiteLLM a partir de litellm.yaml (roda no contêiner).

Por que existe: o modelo de cada apelido vem do .env (os.environ/...), então só na
partida dá para saber quais deployments são locais. Este script:

- marca com a tag ``privado`` todo deployment local (Ollama, TEI, loopback). Com
  ``enable_tag_filtering``, uma chamada com a tag ``privado`` só cai nesses
  deployments; se o grupo não tiver nenhum local, o LiteLLM recusa a chamada.
- recusa a tag ``default``: com ela, uma tag sem par cai no grupo padrão e o dado
  privado poderia ir para a API.
- liga o cache de prefixo (``cache_control_injection_points`` na mensagem de
  sistema) só em modelo Anthropic; modelo local não tem esse cache.

Usa só biblioteca padrão + PyYAML (já presente na imagem do LiteLLM).
Uso: python render_litellm_config.py ENTRADA SAIDA
"""
from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from urllib.parse import urlparse

import yaml

PRIVATE_TAG = "privado"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal", "embeddings", "ollama"}
LOCAL_MODEL_PREFIXES = ("ollama/", "ollama_chat/")
ANTHROPIC_PREFIXES = ("anthropic/", "bedrock/", "vertex_ai/")
SYSTEM_CACHE_POINT = {"location": "message", "role": "system"}


def resolve(value, env: Mapping[str, str]) -> str:
    """Resolve ``os.environ/NOME`` como o LiteLLM faz; outros valores passam direto."""
    if isinstance(value, str) and value.startswith("os.environ/"):
        return env.get(value.split("/", 1)[1], "")
    return "" if value is None else str(value)


def local_hosts(env: Mapping[str, str]) -> set[str]:
    extra = (env.get("HARNESS_PRIVATE_HOSTS") or "").replace(";", ",")
    return LOCAL_HOSTS | {h.strip().lower() for h in extra.split(",") if h.strip()}


def is_local(params: Mapping, env: Mapping[str, str]) -> bool:
    model = resolve(params.get("model"), env).lower()
    if model.startswith(LOCAL_MODEL_PREFIXES):
        return True
    base = resolve(params.get("api_base"), env)
    if not base:
        return False
    host = (urlparse(base).hostname or "").lower()
    return host in local_hosts(env)


def is_anthropic(params: Mapping, env: Mapping[str, str]) -> bool:
    model = resolve(params.get("model"), env).lower()
    if model.startswith("anthropic/"):
        return True
    return model.startswith(ANTHROPIC_PREFIXES) and "claude" in model


def render(config: dict, env: Mapping[str, str]) -> dict:
    cache_mode = (env.get("HARNESS_PROMPT_CACHE") or "auto").strip().lower()
    for deployment in config.get("model_list") or []:
        params = deployment.setdefault("litellm_params", {})
        tags = [t for t in (params.get("tags") or []) if t != PRIVATE_TAG]
        if "default" in tags:
            name = deployment.get("model_name", "?")
            raise ValueError(
                f"deployment '{name}' tem a tag 'default': a tag '{PRIVATE_TAG}' deixaria de ser "
                "garantida (chamada sem par cairia no grupo padrão). Tire a tag 'default'."
            )
        if is_local(params, env):
            tags.append(PRIVATE_TAG)
        if tags:
            params["tags"] = tags
        else:
            params.pop("tags", None)
        if cache_mode == "auto" and is_anthropic(params, env):
            params.setdefault("cache_control_injection_points", [dict(SYSTEM_CACHE_POINT)])
    return config


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("uso: render_litellm_config.py ENTRADA SAIDA", file=sys.stderr)
        return 64
    with open(argv[1], encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}
    try:
        rendered = render(config, os.environ)
    except ValueError as exc:
        print(f"configuração recusada: {exc}", file=sys.stderr)
        return 65
    with open(argv[2], "w", encoding="utf-8") as fh:
        yaml.safe_dump(rendered, fh, sort_keys=False, allow_unicode=True)
    private = [d.get("model_name") for d in rendered.get("model_list") or []
               if PRIVATE_TAG in (d.get("litellm_params", {}).get("tags") or [])]
    print(f"apelidos com tag '{PRIVATE_TAG}': {', '.join(private) or 'nenhum'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
