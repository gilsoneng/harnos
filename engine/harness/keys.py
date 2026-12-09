"""Chaves virtuais do gateway (LiteLLM): uma por cliente, com teto de gasto.

A chave gerada nunca entra no state nem em log: vai para um arquivo do cliente
(permissão 600) ou é mostrada uma única vez no terminal (--show).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

DEFAULT_CLIENTS = ("claude-code", "codex", "painel")
DEFAULT_MODELS = ("fast", "triage", "smart", "judge", "long", "batch", "embed")
DEFAULT_URL = "http://127.0.0.1:4000"
# key_name fica de fora: o LiteLLM o devolve como a chave mascarada (sk-...xxxx).
INFO_FIELDS = ("key_alias", "models", "max_budget", "budget_duration",
               "budget_reset_at", "spend", "blocked", "expires")

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class KeysError(RuntimeError):
    pass


def _urllib_transport(method: str, url: str, headers: dict[str, str],
                      body: bytes | None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL local)
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise KeysError(f"gateway fora do ar em {url.split('/key')[0]}: {exc.reason}") from exc


def default_keys_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "harnos" / "keys"


class GatewayKeys:
    def __init__(self, env: Mapping[str, str], transport: Transport | None = None):
        self.url = (env.get("HARNESS_LITELLM_URL") or DEFAULT_URL).rstrip("/")
        self.master_key = env.get("LITELLM_MASTER_KEY", "")
        if not self.master_key:
            raise KeysError("LITELLM_MASTER_KEY ausente no stack/.env")
        self.budget = float(env.get("HARNESS_KEY_BUDGET_USD") or 5)
        self.duration = env.get("HARNESS_KEY_BUDGET_DURATION") or "1d"
        raw_models = env.get("HARNESS_KEY_MODELS") or ",".join(DEFAULT_MODELS)
        self.models = [m.strip() for m in raw_models.split(",") if m.strip()]
        self.transport = transport or _urllib_transport

    def _call(self, method: str, path: str, payload: dict | None = None) -> Any:
        headers = {"Authorization": f"Bearer {self.master_key}",
                   "Content-Type": "application/json"}
        body = json.dumps(payload).encode() if payload is not None else None
        status, raw = self.transport(method, self.url + path, headers, body)
        if status >= 400:
            detail = raw.decode("utf-8", "replace")[:300]
            raise KeysError(f"{method} {path} devolveu HTTP {status}: {detail}")
        return json.loads(raw or b"{}")

    def list(self) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"return_full_object": "true", "size": 100})
        data = self._call("GET", f"/key/list?{query}")
        keys = data.get("keys", []) if isinstance(data, dict) else data
        return [summarize(k) for k in keys if isinstance(k, dict)]

    def find(self, alias: str) -> dict[str, Any] | None:
        return next((k for k in self.list() if k.get("key_alias") == alias), None)

    def create(self, alias: str) -> str:
        if self.find(alias):
            raise KeysError(f"a chave '{alias}' já existe (veja: harness keys info {alias})")
        data = self._call("POST", "/key/generate", {
            "key_alias": alias,
            "models": self.models,
            "max_budget": self.budget,
            "budget_duration": self.duration,
            "metadata": {"harnos_client": alias},
        })
        key = data.get("key")
        if not key:
            raise KeysError("o gateway não devolveu a chave")
        return key


def summarize(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Só campos de controle; o token (mesmo em hash) nunca é exibido."""
    return {field: raw.get(field) for field in INFO_FIELDS if field in raw}


def save_key(alias: str, key: str, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    path = directory / f"{alias}.key"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(key + "\n")
    os.chmod(path, 0o600)
    return path


def format_row(info: Mapping[str, Any]) -> str:
    spend = info.get("spend") or 0
    budget = info.get("max_budget")
    teto = f"US$ {spend:.4f} de {budget} por {info.get('budget_duration') or '-'}" \
        if budget is not None else f"US$ {spend:.4f}, sem teto"
    models = ",".join(info.get("models") or []) or "todos"
    return f"{info.get('key_alias') or '(sem nome)':<14} {teto:<34} modelos: {models}"
