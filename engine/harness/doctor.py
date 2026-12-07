"""Preflight local: Docker, Compose, segredos, portas e espaço em disco."""
from __future__ import annotations

import shutil
import socket
import subprocess
import re
from dataclasses import dataclass
from pathlib import Path

from .spec import Spec


@dataclass
class Check:
    name: str
    status: str  # ok | warn | fail
    detail: str


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def merged_env(project_dir: Path, env: dict[str, str], spec: Spec | None = None) -> dict[str, str]:
    merged = dict(load_env_file(project_dir / "stack" / ".env"))
    if spec is not None:
        for component in spec.enabled():
            value = component.module.get("env_file")
            if not value:
                continue
            path = Path(value)
            merged.update(load_env_file(path if path.is_absolute() else project_dir / path))
    merged.update({k: v for k, v in env.items() if v})
    return merged


def _command_ok(command: list[str], timeout: float = 10) -> tuple[bool, str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    raw = result.stdout if result.returncode == 0 else (result.stderr or result.stdout)
    detail = raw.strip().splitlines()
    return result.returncode == 0, (detail[-1] if detail else f"exit {result.returncode}")


def _port_free(host: str, port: int) -> bool:
    sock = socket.socket()
    try:
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _configured(value: str | None) -> bool:
    if not value:
        return False
    lowered = value.lower()
    return ("change-me" not in lowered and "troque-me" not in lowered
            and value != "0" * 64 and not (value.startswith("<") and value.endswith(">")))


def required_env_for_module(module: dict, env: dict[str, str]) -> list[str]:
    """Resolve requisitos condicionais ao provedor sem registrar valores secretos."""
    required = list(module.get("required_env", []))
    choices = module.get("provider_required_env")
    if not choices:
        return required
    provider = env.get("HARNESS_MODEL_PROVIDER", "openai").strip().lower() or "openai"
    if provider not in choices:
        return required + ["HARNESS_MODEL_PROVIDER"]
    return required + list(choices[provider])



def compose_override_files(env: dict[str, str], project_dir: str | Path) -> list[Path]:
    """Arquivos de sobreposição do compose (HARNESS_COMPOSE_OVERRIDES), em ordem.

    Separados por vírgula ou ponto e vírgula; caminhos relativos partem da pasta do
    projeto. Vazio (padrão) = só o compose principal, comportamento de sempre.
    """
    raw = (env.get("HARNESS_COMPOSE_OVERRIDES") or "").replace(";", ",")
    root = Path(project_dir)
    files: list[Path] = []
    for item in (part.strip() for part in raw.split(",")):
        if item:
            path = Path(item)
            files.append(path if path.is_absolute() else root / path)
    return files


def run_doctor(spec: Spec, project_dir: str | Path, env: dict[str, str]) -> list[Check]:
    root = Path(project_dir)
    checks: list[Check] = []
    docker = shutil.which("docker")
    checks.append(Check("docker-cli", "ok" if docker else "fail",
                        docker or "docker não encontrado no PATH"))
    if docker:
        ok, detail = _command_ok([docker, "version", "--format", "{{.Server.Version}}"])
        checks.append(Check("docker-engine", "ok" if ok else "fail", detail))
        ok, detail = _command_ok([docker, "compose", "version"])
        checks.append(Check("docker-compose", "ok" if ok else "fail", detail))

    effective = merged_env(root, env, spec)
    required: set[str] = set()
    compose_files: set[Path] = set()
    urls: set[str] = set()
    for comp in spec.enabled():
        module = comp.module
        required.update(required_env_for_module(module, effective))
        if module.get("driver") == "compose" and module.get("file"):
            path = Path(module["file"])
            compose_files.add(path if path.is_absolute() else root / path)
        if module.get("url"):
            urls.add(str(module["url"]))
    missing = sorted(name for name in required if not _configured(effective.get(name)))
    checks.append(Check("segredos", "fail" if missing else "ok",
                        "ausentes: " + ", ".join(missing) if missing else "variáveis obrigatórias presentes"))

    # Formato dos segredos sensíveis a formato: pegar aqui evita falha só no `up`.
    fmt_problems: list[str] = []
    enc = effective.get("LANGFUSE_ENCRYPTION_KEY")
    if _configured(enc) and (len(enc) != 64 or any(c not in "0123456789abcdefABCDEF" for c in enc)):
        fmt_problems.append("LANGFUSE_ENCRYPTION_KEY deve ter 64 caracteres hexadecimais")
    for name in ("LANGFUSE_SALT", "LANGFUSE_NEXTAUTH_SECRET"):
        value = effective.get(name)
        if _configured(value) and len(value) < 16:
            fmt_problems.append(f"{name} muito curto (mínimo recomendado 16 caracteres)")
    email = effective.get("LANGFUSE_INIT_USER_EMAIL")
    if _configured(email) and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        fmt_problems.append("LANGFUSE_INIT_USER_EMAIL deve ser um e-mail válido")
    if fmt_problems:
        checks.append(Check("formato-segredos", "fail", "; ".join(fmt_problems)))
    elif not missing:
        checks.append(Check("formato-segredos", "ok", "chaves sensíveis a formato válidas"))
    if compose_files:
        compose_files.update(compose_override_files(effective, root))
    for path in sorted(compose_files):
        checks.append(Check(f"compose:{path.name}", "ok" if path.exists() else "fail", str(path)))

    for url in sorted(urls):
        if "://" not in url:
            continue
        host_port = url.split("://", 1)[1].split("/", 1)[0]
        if ":" not in host_port:
            continue
        host, raw_port = host_port.rsplit(":", 1)
        try:
            port = int(raw_port)
        except ValueError:
            continue
        free = _port_free(host, port)
        checks.append(Check(f"porta:{port}", "ok" if free else "warn",
                            "livre" if free else "em uso (aceitável se o serviço já estiver ativo)"))

    free_gb = shutil.disk_usage(root).free / (1024 ** 3)
    checks.append(Check("disco", "ok" if free_gb >= 10 else "warn", f"{free_gb:.1f} GiB livres"))
    return checks
