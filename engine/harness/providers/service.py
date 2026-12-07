"""Provider service: garante um serviço (LiteLLM, Langfuse, Vector DB...).

Dois modos:
- registro (padrão): grava o manifesto e faz healthcheck best-effort (saúde 'pending'
  quando não há como checar). O lançamento fica a cargo de docker-compose/systemd.
- gerenciado (`module.manage: true` + `module.launch`): o engine LANÇA o processo e
  espera o healthcheck ficar 'ok' (poll no `module.url`). Idempotente: se já está de pé
  (url responde), não relança.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from .base import Ctx, Provider, Resource, split_cmd, write_file
from ..doctor import compose_override_files, required_env_for_module


def _ping(url: str, timeout: float = 1.0) -> bool:
    if url.startswith("tcp://"):
        host_port = url.removeprefix("tcp://")
        host, port = host_port.rsplit(":", 1)
        try:
            with socket.create_connection((host, int(port)), timeout=timeout):
                return True
        except (OSError, ValueError):
            return False
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310
            return r.status < 500
    except Exception:
        return False


class ServiceProvider(Provider):
    kind = "service"

    def _manifest(self, res: Resource, ctx: Ctx) -> Path:
        return ctx.project_dir / ".harness" / "services" / f"{res.rid}.json"

    def desired(self, res: Resource, ctx: Ctx) -> dict[str, Any]:
        m = res.component.module
        watched = list(m.get("watch_files", []))
        if m.get("file"):
            watched.append(m["file"])

        def fingerprint(value: str) -> dict[str, int | str]:
            path = self._compose_path(value, ctx)
            if path is None or not path.exists():
                return {"path": value, "missing": 1}
            stat = path.stat()
            return {"path": value, "mtime_ns": stat.st_mtime_ns, "size": stat.st_size}

        return {
            "driver": m.get("driver", "process"),
            "command": split_cmd(m["start"]) if m.get("start") else [],
            "launch": m.get("launch"),
            "manage": bool(m.get("manage", False)),
            "url": m.get("url"),
            "healthcheck": m.get("healthcheck"),
            "file": m.get("file"),
            "service": m.get("service"),
            "env_file": m.get("env_file"),
            "project_name": m.get("project_name"),
            "required_env": required_env_for_module(m, ctx.env),
            # Metadados seguros: detectam mudanças sem revelar conteúdo de segredos.
            "inputs": [fingerprint(path) for path in dict.fromkeys(watched)],
            "env_input": fingerprint(m["env_file"]) if m.get("env_file") else None,
        }

    @staticmethod
    def _compose_overrides(ctx: Ctx) -> list[Path]:
        return compose_override_files(ctx.env, ctx.project_dir)

    @staticmethod
    def _compose_path(value: str | None, ctx: Ctx) -> Path | None:
        if not value:
            return None
        path = Path(value)
        return path if path.is_absolute() else ctx.project_dir / path

    def _compose_cmd(self, rendered: dict, ctx: Ctx, action: str,
                     force_recreate: bool = False) -> list[str]:
        compose_file = self._compose_path(rendered.get("file"), ctx)
        if compose_file is None:
            raise RuntimeError("serviço compose sem module.file")
        if not compose_file.exists():
            raise RuntimeError(f"compose não encontrado: {compose_file}")
        service = rendered.get("service")
        if not service:
            raise RuntimeError("serviço compose sem module.service")
        cmd = ["docker", "compose", "-f", str(compose_file)]
        for override in self._compose_overrides(ctx):
            if not override.exists():
                raise RuntimeError(f"HARNESS_COMPOSE_OVERRIDES aponta para arquivo ausente: {override}")
            cmd.extend(["-f", str(override)])
        env_file = self._compose_path(rendered.get("env_file"), ctx)
        if env_file:
            cmd.extend(["--env-file", str(env_file)])
        if rendered.get("project_name"):
            cmd.extend(["--project-name", rendered["project_name"]])
        cmd.append(action)
        if action == "up":
            cmd.append("-d")
            if force_recreate:
                cmd.append("--force-recreate")
        cmd.append(service)
        return cmd

    @staticmethod
    def _check_required_env(rendered: dict, ctx: Ctx) -> None:
        missing = [name for name in rendered.get("required_env", []) if not ctx.env.get(name)]
        if missing:
            raise RuntimeError("variáveis obrigatórias ausentes: " + ", ".join(missing))

    def read(self, res: Resource, ctx: Ctx) -> dict[str, Any] | None:
        p = self._manifest(res, ctx)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def apply(self, res: Resource, rendered: dict, ctx: Ctx) -> dict[str, Any]:
        p = self._manifest(res, ctx)
        # o manifesto persistido não guarda estado volátil (pid) — só o desejado
        write_file(p, json.dumps({k: rendered[k] for k in
                                  ("driver", "command", "launch", "manage", "url",
                                   "healthcheck", "file", "service", "env_file",
                                   "project_name", "required_env", "inputs", "env_input")},
                                 indent=2, ensure_ascii=False))
        outputs: dict[str, Any] = {"manifest": str(p.relative_to(ctx.project_dir)),
                                   "url": rendered.get("url")}
        if rendered.get("manage"):
            self._check_required_env(rendered, ctx)
        if rendered.get("manage") and rendered.get("driver") == "compose":
            cmd = self._compose_cmd(rendered, ctx, "up", ctx.apply_action == "update")
            proc = subprocess.run(cmd, cwd=str(ctx.project_dir), env={**os.environ, **ctx.env},
                                  capture_output=True, text=True, timeout=300)  # noqa: S603
            if proc.returncode:
                detail = (proc.stderr or proc.stdout).strip().splitlines()
                raise RuntimeError(f"docker compose falhou para {res.rid}: " +
                                   (detail[-1] if detail else f"exit {proc.returncode}"))
            outputs["compose_service"] = rendered.get("service")
            outputs["compose_file"] = rendered.get("file")
            if not self._wait_for_health(rendered, ctx):
                raise RuntimeError(f"serviço {res.rid} não ficou saudável no prazo")
        elif rendered.get("manage") and rendered.get("launch"):
            url = rendered.get("url")
            if url and _ping(url):
                outputs["pid"] = None  # já de pé (idempotente)
            else:
                logf = ctx.project_dir / ".harness" / "services" / f"{res.rid}.log"
                logf.parent.mkdir(parents=True, exist_ok=True)
                proc = subprocess.Popen(  # noqa: S603
                    rendered["launch"], stdout=open(logf, "w"),
                    stderr=subprocess.STDOUT, cwd=str(ctx.project_dir),
                )
                outputs["pid"] = proc.pid
                # espera ficar saudável
                if not self._wait_for_health(rendered, ctx):
                    raise RuntimeError(f"serviço {res.rid} não ficou saudável no prazo")
        return outputs

    @staticmethod
    def _wait_for_health(rendered: dict, ctx: Ctx) -> bool:
        url = rendered.get("url")
        if not url:
            return True
        deadline = time.time() + float(ctx.env.get("HARNESS_HEALTH_TIMEOUT", "240"))
        while time.time() < deadline and not _ping(url):
            time.sleep(0.5)
        return _ping(url)

    def healthcheck(self, res, rendered, outputs, ctx) -> str:
        url = rendered.get("url")
        if not url:
            return "pending"
        return "ok" if _ping(url) else ("degraded" if rendered.get("manage") else "pending")

    def destroy(self, res: Resource, state_entry: dict, ctx: Ctx) -> None:
        rendered = self.desired(res, ctx) if res.component else None
        if rendered and rendered.get("manage") and rendered.get("driver") == "compose":
            cmd = self._compose_cmd(rendered, ctx, "stop")
            subprocess.run(cmd, cwd=str(ctx.project_dir), env={**os.environ, **ctx.env},
                           capture_output=True, text=True, timeout=120, check=False)  # noqa: S603
        pid = (state_entry.get("outputs", {}) or {}).get("pid")
        if pid:
            try:
                import signal
                os.kill(pid, signal.SIGTERM)
            except Exception:
                pass
        p = self._manifest(res, ctx)
        if p.exists():
            p.unlink()

    def operate(self, res: Resource, rendered: dict, ctx: Ctx, action: str) -> dict[str, Any]:
        """Ações explícitas para a UI; não alteram o estado desejado do spec."""
        if not rendered.get("manage") or rendered.get("driver") != "compose":
            raise RuntimeError("operação disponível apenas para serviços Compose gerenciados")
        if action not in {"start", "stop", "restart"}:
            raise RuntimeError(f"ação de serviço inválida: {action}")
        compose_action = "up" if action == "start" else action
        cmd = self._compose_cmd(rendered, ctx, compose_action)
        proc = subprocess.run(cmd, cwd=str(ctx.project_dir), env={**os.environ, **ctx.env},
                              capture_output=True, text=True, timeout=300)  # noqa: S603
        if proc.returncode:
            detail = (proc.stderr or proc.stdout).strip().splitlines()
            raise RuntimeError(detail[-1] if detail else f"docker compose {action} falhou")
        if action in {"start", "restart"} and not self._wait_for_health(rendered, ctx):
            raise RuntimeError(f"serviço {res.rid} não ficou saudável no prazo")
        return {"compose_service": rendered.get("service"), "url": rendered.get("url")}

    def logs(self, res: Resource, rendered: dict, ctx: Ctx, tail: int = 200) -> str:
        if not rendered.get("manage") or rendered.get("driver") != "compose":
            raise RuntimeError("logs disponíveis apenas para serviços Compose gerenciados")
        cmd = self._compose_cmd(rendered, ctx, "logs")
        cmd[cmd.index("logs") + 1:cmd.index("logs") + 1] = ["--no-color", "--tail", str(max(1, min(tail, 1000)))]
        proc = subprocess.run(cmd, cwd=str(ctx.project_dir), env={**os.environ, **ctx.env},
                              capture_output=True, text=True, timeout=60)  # noqa: S603
        if proc.returncode:
            raise RuntimeError((proc.stderr or proc.stdout).strip() or "falha ao obter logs")
        return proc.stdout
