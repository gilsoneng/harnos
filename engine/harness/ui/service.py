"""Serviços de aplicação do painel local.

Esta camada é deliberadamente separada da CLI: ambas chamam o mesmo motor declarativo,
mas a UI trabalha com estruturas serializáveis, jobs e revisões de arquivos.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import importlib
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import yaml

from .. import benchmark as bench
from .. import engine, graph, providers
from ..doctor import load_env_file, merged_env, run_doctor
from ..providers import Ctx, Resource
from ..spec import Component, Spec, SpecError, load_spec
from ..state import load_state
from . import topology as topology_profiles


SAFE_ENV_NAMES = {
    "HARNESS_LITELLM_URL", "HARNESS_RERANK_URL", "HARNESS_EMBEDDING_MODEL",
    "HARNESS_HEALTH_TIMEOUT", "LANGFUSE_INIT_USER_EMAIL", "LANGFUSE_INIT_USER_NAME",
    "MINIO_ROOT_USER",
}
SECRET_MARKERS = ("KEY", "SECRET", "PASSWORD", "TOKEN", "AUTH", "SALT", "ENCRYPTION")
DOCUMENTS = {
    "components": "components.yaml",
    "litellm": "engine/stack/litellm.yaml",
    "compose": "engine/stack/docker-compose.yml",
    "agents": "AGENTS.md",
}

# Os blocos são uma visão operacional da mesma spec declarativa. Eles não
# substituem o components.yaml: apenas reduzem o número de decisões que uma
# pessoa precisa tomar para preparar o ambiente.
OPERATION_BLOCKS: tuple[dict[str, Any], ...] = (
    {"id": "prepare", "title": "Preparar projeto", "icon": "1",
     "purpose": "Cria a base portátil: regras, núcleo, CLI e MCP.",
     "components": ("sources", "instructions", "core-lib", "tools-cli", "tools-mcp")},
    {"id": "models", "title": "Modelos e gateway", "icon": "2",
     "purpose": "Centraliza modelos, roteamento, cache e embeddings.",
     "components": ("model-gateway", "embeddings")},
    {"id": "memory", "title": "Memória inteligente", "icon": "3",
     "purpose": "Indexa conhecimento e recupera contexto com fallback local.",
     "components": ("memory-mcp", "mem-structural", "mem-semantic", "reranker", "mem-wiki")},
    {"id": "observability", "title": "Observabilidade", "icon": "4",
     "purpose": "Registra latência, uso, custo e qualidade no Langfuse.",
     "components": ("observability",)},
    {"id": "clients", "title": "Clientes e integrações", "icon": "5",
     "purpose": "Propaga ferramentas e aceleradores para os clientes de IA.",
     "components": ("config-propagation", "client-accelerators", "mcp-registry", "sandbox", "guardrails")},
)

TEMPLATES: dict[str, dict[str, Any]] = {
    "essential": {
        "id": "essential", "title": "Essencial", "level": "Comece aqui",
        "purpose": "Um harness portátil com regras, CLI, MCP e fallback local.",
        "audience": "Projetos que querem padronizar agentes sem depender de Docker.",
        "requirements": ["Python 3.10+"], "resources": "Leve; não inicia serviços Docker.",
        "components": {"sources", "instructions", "core-lib", "tools-cli", "tools-mcp", "config-propagation", "client-accelerators"},
    },
    "memory": {
        "id": "memory", "title": "Memória inteligente", "level": "Conhecimento semântico",
        "purpose": "Adiciona gateway, embeddings, pgvector, reranker e vault de notas.",
        "audience": "Projetos que precisam recuperar código, documentação e decisões.",
        "requirements": ["Python 3.10+", "Docker Desktop", "OPENAI_API_KEY"],
        "resources": "Moderado; o primeiro download do BGE pode levar alguns minutos.",
        "components": {"sources", "instructions", "core-lib", "tools-cli", "tools-mcp", "config-propagation", "client-accelerators", "model-gateway", "embeddings", "memory-mcp", "mem-structural", "mem-semantic", "reranker", "mem-wiki"},
    },
    "complete": {
        "id": "complete", "title": "Stack completa", "level": "Operação observável",
        "purpose": "Completa a memória inteligente com rastreabilidade e métricas Langfuse.",
        "audience": "Times que precisam operar agentes com custo, latência e auditoria local.",
        "requirements": ["Python 3.10+", "Docker Desktop", "OPENAI_API_KEY", "recursos para Langfuse"],
        "resources": "Mais completo; inclui PostgreSQL, ClickHouse, Redis e MinIO.",
        "components": {"sources", "instructions", "core-lib", "tools-cli", "tools-mcp", "config-propagation", "client-accelerators", "model-gateway", "embeddings", "memory-mcp", "mem-structural", "mem-semantic", "reranker", "mem-wiki", "observability"},
    },
}


class UiError(ValueError):
    """Erro seguro para exibir na interface."""


class RevisionConflict(UiError):
    """Conflito de revisão: o arquivo mudou fora do painel e precisa ser reconciliado."""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# Heurística do router de memória (espelha core_lib/memory_router.route_kind):
# estrutural -> Graphify, semântico -> Vector DB, humano/decisão -> Wiki.
_MEMORY_STRUCTURAL_HINTS = {"chama", "calls", "importa", "imports", "depende", "depends",
                            "quem", "usa", "uses", "função", "function", "classe", "class",
                            "schema", "referencia"}
_MEMORY_WIKI_HINTS = {"decisão", "decisao", "decision", "nota", "note", "reunião", "reuniao",
                      "porque", "why", "contexto", "cliente"}


def _route_memory_kind(query: str) -> str:
    q = (query or "").lower()
    if any(hint in q for hint in _MEMORY_STRUCTURAL_HINTS):
        return "structural"
    if any(hint in q for hint in _MEMORY_WIKI_HINTS):
        return "wiki"
    return "semantic"


# Perfil de benchmark padrão (modo lógico) — semeado quando o projeto ainda não
# tem perfis, para o painel funcionar sem exigir criação manual. Perfis físicos
# (que sobem/derrubam serviços) precisam ser criados explicitamente e confirmados.
_DEFAULT_BENCHMARK_WEIGHTS = {"quality": 50, "cost": 15, "latency": 15, "tokens": 10, "reliability": 10}
_DEFAULT_BENCHMARK_PROFILE = {
    "id": "logico-padrao", "name": "Lógico (padrão)", "mode": "logical",
    "weights": dict(_DEFAULT_BENCHMARK_WEIGHTS), "restoreServices": True,
    "description": "Compara variantes pelo gateway atual, sem alterar serviços do projeto.",
}


def _digest(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def is_secret_name(name: str, value: str = "") -> bool:
    if name in SAFE_ENV_NAMES:
        return False
    return any(marker in name.upper() for marker in SECRET_MARKERS) or (
        name.endswith("_URL") and "@" in value and "://" in value
    )


def redact(value: Any) -> Any:
    """Remove valores sensíveis antes de eventos, logs e histórico."""
    if isinstance(value, dict):
        return {key: ("***" if is_secret_name(str(key), str(item)) else redact(item))
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    if not isinstance(value, str):
        return value
    value = re.sub(r"(?i)(sk-[a-z0-9_-]{8,}|pk-[a-z0-9_-]{8,})", "***", value)
    value = re.sub(r"(?i)(password|secret|token|api[_-]?key)\s*[=:]\s*[^\s,]+", r"\1=***", value)
    value = re.sub(r"(://[^:/\s]+:)[^@/\s]+@", r"\1***@", value)
    return value


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def _local_app_data() -> Path:
    override = os.environ.get("HARNESS_UI_HOME")
    if override:
        return Path(override).expanduser()
    root = os.environ.get("LOCALAPPDATA")
    return Path(root) / "HarnOS" if root else Path.home() / ".harnos"


class ProjectRegistry:
    def __init__(self, path: Path | None = None):
        self.path = path or _local_app_data() / "projects.json"
        self._lock = threading.RLock()

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": 1, "active": None, "projects": []}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {"version": 1, "active": None, "projects": []}

    def _write(self, data: dict[str, Any]) -> None:
        _atomic_write(self.path, json.dumps(data, indent=2, ensure_ascii=False))

    @staticmethod
    def normalize(value: str | Path) -> Path:
        path = Path(value).expanduser().resolve()
        if not path.is_absolute() or not (path / "components.yaml").is_file():
            raise UiError("A pasta precisa conter components.yaml")
        return path

    def register(self, value: str | Path, activate: bool = True) -> dict[str, Any]:
        path = self.normalize(value)
        pid = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:16]
        with self._lock:
            data = self._read()
            projects = [p for p in data["projects"] if p["id"] != pid]
            record = {"id": pid, "path": str(path), "name": path.name, "lastOpened": _now()}
            projects.insert(0, record)
            data["projects"] = projects[:30]
            if activate:
                data["active"] = pid
            self._write(data)
        return record

    def list(self) -> dict[str, Any]:
        with self._lock:
            return self._read()

    def get(self, pid: str) -> dict[str, Any]:
        for project in self.list().get("projects", []):
            if project["id"] == pid:
                self.normalize(project["path"])
                return project
        raise UiError("Projeto não cadastrado")

    def activate(self, pid: str) -> dict[str, Any]:
        project = self.get(pid)
        with self._lock:
            data = self._read()
            data["active"] = pid
            self._write(data)
        return project


class JobManager:
    def __init__(self):
        self.jobs: dict[str, dict[str, Any]] = {}
        self.locks: dict[str, threading.Lock] = {}
        self._lock = threading.RLock()

    def _project_lock(self, project_id: str) -> threading.Lock:
        with self._lock:
            return self.locks.setdefault(project_id, threading.Lock())

    def submit(self, project_id: str, kind: str, fn: Callable[[Callable[[dict[str, Any]], None]], Any]) -> dict[str, Any]:
        with self._lock:
            lock = self._project_lock(project_id)
            if lock.locked():
                raise UiError("Já existe uma operação em andamento para este projeto")
            job_id = secrets.token_urlsafe(12)
            job = {"id": job_id, "kind": kind, "status": "queued", "createdAt": _now(),
                   "events": [], "result": None, "error": None}
            self.jobs[job_id] = job

        def emit(event: dict[str, Any]) -> None:
            event = {"at": _now(), **redact(event)}
            with self._lock:
                job["events"].append(event)

        def runner() -> None:
            if not lock.acquire(blocking=False):
                job.update(status="failed", error="Operação concorrente detectada", finishedAt=_now())
                return
            job["status"] = "running"
            emit({"type": "job", "phase": "started", "kind": kind})
            try:
                job["result"] = redact(fn(emit))
                job["status"] = "completed"
                emit({"type": "job", "phase": "completed"})
            except Exception as exc:  # interface deve continuar mesmo com um provider indisponível
                job["error"] = redact(str(exc))
                job["status"] = "failed"
                emit({"type": "job", "phase": "failed", "error": str(exc)})
            finally:
                job["finishedAt"] = _now()
                lock.release()

        threading.Thread(target=runner, name=f"harness-ui-{kind}", daemon=True).start()
        return {key: job[key] for key in ("id", "kind", "status", "createdAt")}

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self.jobs:
                raise UiError("Job não encontrado")
            return redact(dict(self.jobs[job_id]))


class ControlPlane:
    def __init__(self, registry: ProjectRegistry | None = None, jobs: JobManager | None = None):
        self.registry = registry or ProjectRegistry()
        self.jobs = jobs or JobManager()
        self.plan_tokens: dict[str, dict[str, Any]] = {}
        self._memory_lock = threading.Lock()

    def register_project(self, path: str) -> dict[str, Any]:
        return self.registry.register(path)

    def _project(self, pid: str) -> tuple[dict[str, Any], Path, Spec, dict[str, str]]:
        project = self.registry.get(pid)
        root = Path(project["path"])
        spec = load_spec(root / "components.yaml")
        # O painel sempre enxerga o .env padrão do stack, mesmo quando um projeto
        # ainda não habilitou um serviço Compose que o declare no components.yaml.
        env = load_env_file(root / "engine/stack/.env")
        env.update(merged_env(root, dict(os.environ), spec))
        return project, root, spec, env

    @staticmethod
    def _plan_data(plan: engine.Plan) -> dict[str, Any]:
        return {"changes": [asdict(change) for change in plan.changes], "summary": plan.summary(),
                "hasChanges": plan.has_changes}

    def _revisions(self, root: Path) -> dict[str, str]:
        paths = [root / rel for rel in DOCUMENTS.values() if (root / rel).exists()]
        env = root / "engine/stack/.env"
        if env.exists():
            paths.append(env)
        state = root / ".harness/state.json"
        if state.exists():
            paths.append(state)
        return {str(path.relative_to(root)).replace("\\", "/"): _digest(path.read_bytes()) for path in paths}

    @staticmethod
    def _configured(value: str | None) -> bool:
        if not value:
            return False
        value = value.lower()
        return "change-me" not in value and "troque-me" not in value and value != "0" * 64

    @staticmethod
    def _help_for(component: Component) -> dict[str, str]:
        return {
            "title": component.role or component.id,
            "summary": f"{component.tool or component.type} no bloco {component.layer or 'principal'}.",
            "why": component.disable_impact or "Mantém esta capacidade disponível no Harness.",
            "impact": component.disable_impact or "A remoção pode limitar capacidades dependentes.",
        }

    def _component_blockers(self, component: Component, env: dict[str, str], checks: list[Any],
                            provider_by_token: dict[str, str], component_by_id: dict[str, Component]) -> list[dict[str, str]]:
        blockers: list[dict[str, str]] = []
        missing = [name for name in component.module.get("required_env", [])
                   if not self._configured(env.get(name))]
        if missing:
            blockers.append({"kind": "secret", "title": "Configure as variáveis obrigatórias",
                             "detail": ", ".join(missing), "action": "configurar-requisitos"})
        if component.module.get("driver") == "compose":
            failed = {check.name: check.detail for check in checks if check.status == "fail"}
            docker_failures = [name for name in ("docker-cli", "docker-engine", "docker-compose") if name in failed]
            if docker_failures:
                blockers.append({"kind": "docker", "title": "Docker Desktop não está pronto",
                                 "detail": "; ".join(failed[name] for name in docker_failures),
                                 "action": "corrigir-bloqueios"})
            compose_name = f"compose:{Path(str(component.module.get('file', ''))).name}"
            if compose_name in failed:
                blockers.append({"kind": "file", "title": "Arquivo Compose ausente",
                                 "detail": failed[compose_name], "action": "corrigir-bloqueios"})
        for token in component.consumes:
            provider_id = provider_by_token.get(token)
            provider = component_by_id.get(provider_id or "")
            if provider is not None and not provider.enabled:
                blockers.append({"kind": "dependency", "title": "Dependência desabilitada",
                                 "detail": f"Ative {provider.id} para fornecer {token}.",
                                 "action": "habilitar-bloco"})
        return blockers

    @staticmethod
    def _operational_state(component: Component, health: str, blockers: list[dict[str, str]]) -> tuple[str, str, str]:
        """Retorna estado, prontidão e ação sem misturar estado desejado e saúde."""
        if not component.enabled:
            return "inactive", "inactive", "habilitar-bloco"
        if blockers or health == "error":
            return "inoperable", "blocked", blockers[0]["action"] if blockers else "corrigir-bloqueios"
        if health in {"ok", "degraded", "pending", "running"}:
            return "active", "running", "reiniciar" if health == "degraded" else "parar-temporariamente"
        return "enabled", "ready", "preparar-e-iniciar"

    @staticmethod
    def _state_reason(state: str, health: str, blockers: list[dict[str, str]]) -> str:
        if state == "inactive":
            return "Desabilitado no projeto. Nenhum recurso será iniciado."
        if blockers:
            return blockers[0]["title"] + ": " + blockers[0]["detail"]
        if state == "active":
            return "Em execução" + (" com degradação controlada." if health == "degraded" else " e respondendo.")
        return "Tudo está configurado; falta preparar ou iniciar o recurso."

    def _block_data(self, components: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_id = {item["id"]: item for item in components}
        blocks: list[dict[str, Any]] = []
        for definition in OPERATION_BLOCKS:
            members = [by_id[item] for item in definition["components"] if item in by_id]
            if not members:
                continue
            states = [item["operationalState"] for item in members]
            if any(item == "inoperable" for item in states):
                state = "inoperable"
            elif all(item == "inactive" for item in states):
                state = "inactive"
            elif any(item == "active" for item in states):
                state = "active"
            else:
                state = "enabled"
            blockers = [blocker for item in members for blocker in item["blockers"]]
            ready = sum(item["operationalState"] in {"active", "enabled"} for item in members)
            action = ("corrigir-bloqueios" if blockers else "habilitar-bloco" if state == "inactive"
                      else "preparar-e-iniciar" if state == "enabled" else "ver-operacao")
            blocks.append({**definition, "components": [item["id"] for item in members],
                           "state": state, "health": "degraded" if any(item["health"] == "degraded" for item in members) else "ok",
                           "progress": {"ready": ready, "total": len(members)}, "blockers": blockers,
                           "recommendedAction": action})
        return blocks

    def _spec_with_states(self, spec: Spec, enabled_ids: set[str] | None = None,
                          disabled_ids: set[str] | None = None) -> Spec:
        enabled_ids, disabled_ids = enabled_ids or set(), disabled_ids or set()
        return Spec(spec.harness, [replace(component, enabled=True) if component.id in enabled_ids
                                   else replace(component, enabled=False) if component.id in disabled_ids else component
                                   for component in spec.components])

    @staticmethod
    def _enable_closure(spec: Spec, ids: set[str]) -> set[str]:
        providers_by_token = {token: component.id for component in spec.components for token in component.provides}
        closure = set(ids)
        pending = list(ids)
        while pending:
            component = spec.by_id(pending.pop())
            if component is None:
                continue
            for token in component.consumes:
                provider_id = providers_by_token.get(token)
                if provider_id and provider_id not in closure:
                    closure.add(provider_id)
                    pending.append(provider_id)
        return closure

    @staticmethod
    def _disable_closure(spec: Spec, ids: set[str]) -> set[str]:
        providers_by_token = {token: component.id for component in spec.components for token in component.provides}
        closure = set(ids)
        changed = True
        while changed:
            changed = False
            for component in spec.components:
                providers = {providers_by_token.get(token, token) for token in component.consumes}
                if component.id not in closure and any(provider in closure for provider in providers):
                    closure.add(component.id)
                    changed = True
        return closure

    @staticmethod
    def _write_component_states(root: Path, states: dict[str, bool]) -> None:
        if not states:
            return
        path = root / "components.yaml"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        for component_id, enabled in states.items():
            start = next((index for index, line in enumerate(lines)
                          if re.match(rf"\s*-\s+id:\s*{re.escape(component_id)}\s*$", line)), None)
            if start is None:
                raise UiError(f"Componente não encontrado: {component_id}")
            end = next((index for index in range(start + 1, len(lines)) if re.match(r"\s*-\s+id:\s*", lines[index])), len(lines))
            current = next((index for index in range(start + 1, end) if re.match(r"\s+enabled:\s*", lines[index])), None)
            replacement = f"    enabled: {'true' if enabled else 'false'}\n"
            if current is None:
                lines.insert(start + 1, replacement)
            else:
                lines[current] = replacement
        _atomic_write(path, "".join(lines))

    def snapshot(self, pid: str) -> dict[str, Any]:
        project, root, spec, env = self._project(pid)
        checks = run_doctor(spec, root, env)
        current = engine.status(root, spec, env)
        plan = engine.plan(spec, root, env=env)
        provider_by_token = {token: component.id for component in spec.components for token in component.provides}
        component_by_id = {component.id: component for component in spec.components}
        components = []
        for component in spec.components:
            dependents = [other.id for other in spec.components if component.id in other.consumes or
                          any(provider_by_token.get(token) == component.id for token in other.consumes)]
            module = component.module
            health = current.get(component.id, {}).get("health", "absent")
            blockers = self._component_blockers(component, env, checks, provider_by_token, component_by_id)
            state, readiness, recommended = self._operational_state(component, health, blockers)
            components.append({
                "id": component.id, "layer": component.layer, "role": component.role,
                "tool": component.tool, "type": component.type, "enabled": component.enabled,
                "essential": component.essential, "provides": component.provides,
                "consumes": component.consumes, "dependents": sorted(set(dependents)),
                "disableImpact": component.disable_impact, "health": health,
                "endpoint": module.get("url"), "managed": bool(module.get("manage")),
                "composeService": module.get("service"),
                "capabilities": (["start", "stop", "restart", "logs"]
                                  if component.type == "service" and module.get("manage") and module.get("driver") == "compose" else []),
                "desiredState": "enabled" if component.enabled else "inactive",
                "runtimeState": health if component.enabled else "not-requested",
                "operationalState": state, "readiness": readiness,
                "stateReason": self._state_reason(state, health, blockers),
                "blockers": blockers, "recommendedAction": recommended,
                "lastCheckedAt": _now(), "help": self._help_for(component),
            })
        health = {"ok": 0, "degraded": 0, "pending": 0, "stopped": 0, "absent": 0, "error": 0}
        for item in components:
            key = item["health"] if item["health"] in health else "absent"
            health[key] += 1
        operational = {"active": 0, "enabled": 0, "inoperable": 0, "inactive": 0}
        for item in components:
            operational[item["operationalState"]] += 1
        return {"project": project, "harness": spec.harness, "components": components,
                "health": health, "doctor": [asdict(check) for check in checks],
                "operational": operational, "blocks": self._block_data(components),
                "plan": self._plan_data(plan), "revisions": self._revisions(root),
                "lastCheckedAt": _now(),
                "legend": [
                    {"id": "active", "label": "Ativo", "detail": "Habilitado e em execução."},
                    {"id": "enabled", "label": "Habilitado", "detail": "Pronto, mas ainda não executando."},
                    {"id": "inoperable", "label": "Inoperável", "detail": "Há um bloqueio que precisa ser resolvido."},
                    {"id": "inactive", "label": "Inativo", "detail": "Desabilitado no projeto."},
                ]}

    def doctor(self, pid: str) -> list[dict[str, Any]]:
        _, root, spec, env = self._project(pid)
        return [asdict(check) for check in run_doctor(spec, root, env)]

    def validate(self, pid: str) -> dict[str, Any]:
        _, _, spec, _ = self._project(pid)
        issues = graph.validate(spec)
        return {"valid": not issues, "issues": issues, "enabled": len(spec.enabled())}

    def _cache_plan(self, pid: str, root: Path, plan: engine.Plan, *, enable_components: set[str] | None = None,
                    disable_components: set[str] | None = None, intent: str = "reconcile", target: str = "") -> dict[str, Any]:
        revisions = self._revisions(root)
        enable_components, disable_components = enable_components or set(), disable_components or set()
        payload = {"project": pid, "revisions": revisions, "plan": self._plan_data(plan),
                   "enable": sorted(enable_components), "disable": sorted(disable_components), "intent": intent, "target": target}
        token = _digest(json.dumps(payload, sort_keys=True).encode("utf-8"))
        self.plan_tokens[token] = {"pid": pid, "revisions": revisions, "created": time.time(),
                                   "enable_components": sorted(enable_components), "disable_components": sorted(disable_components),
                                   "intent": intent, "target": target}
        return {"planId": token, **self._plan_data(plan), "revisions": revisions,
                "intent": intent, "target": target,
                "specChanges": ([{"component": item, "action": "enable"} for item in sorted(enable_components)] +
                                [{"component": item, "action": "disable"} for item in sorted(disable_components)])}

    def create_plan(self, pid: str) -> dict[str, Any]:
        _, root, spec, env = self._project(pid)
        plan = engine.plan(spec, root, env=env)
        return self._cache_plan(pid, root, plan)

    # ------------------------------------------------------------------ #
    # Camada de capacidade (Fase U0 do redesenho). Reusa _project /
    # _spec_with_states / _cache_plan / engine. Aditivo: não altera nada acima.
    # ------------------------------------------------------------------ #
    def capabilities(self) -> dict[str, Any]:
        from ..capability import CapabilityCatalog
        cat = CapabilityCatalog()
        return {"capabilities": cat.list(), "profiles": cat.list_profiles()}

    def capability_plan(self, pid: str, capability_ids: list[str],
                        profile: str = "managed") -> dict[str, Any]:
        from ..capability import CapabilityCatalog, IntentPlanner
        _, root, spec, env = self._project(pid)
        planner = IntentPlanner(CapabilityCatalog())
        missing = planner.missing_from_spec(capability_ids, spec)
        if missing:
            raise UiError(f"capacidade exige componentes ausentes no projeto: {sorted(missing)}")
        needed = planner.required_components(capability_ids, spec)
        preview = self._spec_with_states(spec, enabled_ids=needed)
        plan = engine.plan(preview, root, env=env)
        # Só entram no token os componentes que ainda NÃO estão habilitados — assim
        # o apply da capacidade (via /apply com este planId) realmente os habilita,
        # e o specChanges reflete apenas o que muda. (Sem isto o token vinha vazio e
        # aplicar uma capacidade não habilitava nada.)
        to_enable = {cid for cid in needed if not spec.by_id(cid).enabled}
        result = self._cache_plan(pid, root, plan, enable_components=to_enable,
                                  intent="enable-capability", target=",".join(capability_ids))
        result.update({"capabilities": capability_ids, "profile": profile,
                       "components": sorted(needed)})
        return result

    def capability_readiness(self, pid: str, capability_id: str) -> dict[str, Any]:
        from ..capability import CapabilityCatalog, ReadinessService
        _, root, spec, env = self._project(pid)
        status = engine.status(root, spec, env)
        result = ReadinessService(CapabilityCatalog()).evaluate(capability_id, status, spec)
        return asdict(result)

    def onboarding_get(self, pid: str) -> dict[str, Any]:
        from ..capability import load_checkpoint
        _, root, _, _ = self._project(pid)
        return load_checkpoint(root)

    def onboarding_save(self, pid: str, data: dict[str, Any]) -> dict[str, Any]:
        from ..capability import save_checkpoint
        _, root, _, _ = self._project(pid)
        save_checkpoint(root, data)
        return {"ok": True}

    # ------------------------------------------------------------------ #
    # RECUPERAÇÃO: os métodos abaixo (benchmark/topologia/routers) foram
    # perdidos num acidente de edição da service.py e ainda não foram
    # reconstruídos. Ficam como stubs seguros para o painel SUBIR e o núcleo
    # + a camada de capacidade funcionarem; as abas avançadas mostram um erro
    # claro em vez de derrubar o servidor. topology.py e benchmark.py (a lógica)
    # estão intactos — a reconstrução destes invólucros é o próximo passo.
    # ------------------------------------------------------------------ #
    def _lost(self, feature: str):
        raise UiError(f"{feature} indisponível: função da UI perdida em um acidente de "
                      "edição e ainda não reconstruída. O núcleo e a camada de capacidade "
                      "seguem funcionando.")

    def observability_probe(self, pid: str) -> dict[str, Any]:
        # Fallback funcional: devolve o estado atual de observabilidade.
        return self.observability(pid)

    # ---------------------------------------------------------------- #
    # Topologias — perfis versionáveis do grafo. Reconstruídos sobre o
    # topology.py intacto (from_spec/normalize/validate/changes). Persistem
    # em <root>/.harness/topologies/<id>.json e NUNCA aplicam implicitamente.
    # ---------------------------------------------------------------- #
    def _topologies_dir(self, root: Path) -> Path:
        return root / ".harness/topologies"

    def _topology_path(self, root: Path, topology_id: str) -> Path:
        return self._topologies_dir(root) / (topology_profiles._safe_id(topology_id) + ".json")

    def topology_list(self, pid: str) -> list[dict[str, Any]]:
        _, root, _, _ = self._project(pid)
        directory = self._topologies_dir(root)
        items: list[dict[str, Any]] = []
        if directory.exists():
            for path in sorted(directory.glob("*.json")):
                content = path.read_bytes()
                try:
                    data = json.loads(content.decode("utf-8"))
                except json.JSONDecodeError:
                    continue
                items.append({
                    "id": data.get("id", path.stem),
                    "name": data.get("name", path.stem),
                    "description": data.get("description", ""),
                    "archived": bool(data.get("archived", False)),
                    "revision": _digest(content),
                })
        return items

    def topology_get(self, pid: str, topology_id: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        path = self._topology_path(root, topology_id)
        if not path.exists():
            raise UiError("Topologia não encontrada")
        content = path.read_bytes()
        data = json.loads(content.decode("utf-8"))
        data["revision"] = _digest(content)
        return data

    def save_topology(self, pid: str, topology_id: str, payload: dict[str, Any],
                      revision: str = "") -> dict[str, Any]:
        _, root, spec, _ = self._project(pid)
        try:
            normalized = topology_profiles.normalize(payload, spec, topology_id)
        except ValueError as exc:
            raise UiError(str(exc)) from exc
        path = self._topology_path(root, normalized["id"])
        if path.exists() and revision:
            if _digest(path.read_bytes()) != revision:
                raise RevisionConflict("Topologia alterada fora do painel; recarregue antes de salvar")
        content = json.dumps(normalized, indent=2, ensure_ascii=False)
        _atomic_write(path, content)
        self._activity(root, "topology", {"id": normalized["id"]})
        result = dict(normalized)
        # A revisão precisa refletir os bytes gravados em disco (o modo texto pode
        # traduzir \n->\r\n no Windows); ler de volta mantém save/list/archive coerentes.
        result["revision"] = _digest(path.read_bytes())
        return result

    def validate_topology(self, pid: str, topology_id: str) -> dict[str, Any]:
        _, _, spec, _ = self._project(pid)
        data = self.topology_get(pid, topology_id)
        issues = topology_profiles.validate(data, spec)
        return {"valid": not issues, "issues": issues}

    def plan_topology(self, pid: str, topology_id: str) -> dict[str, Any]:
        _, _, spec, _ = self._project(pid)
        data = self.topology_get(pid, topology_id)
        issues = topology_profiles.validate(data, spec)
        # Preview puro: descreve as mudanças de estado sem tocar em components.yaml.
        return {"topology": data, "specChanges": topology_profiles.changes(data, spec),
                "valid": not issues, "issues": issues}

    def archive_topology(self, pid: str, topology_id: str, revision: str = "") -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        path = self._topology_path(root, topology_id)
        if not path.exists():
            raise UiError("Topologia não encontrada")
        content = path.read_bytes()
        if revision and _digest(content) != revision:
            raise RevisionConflict("Topologia alterada fora do painel; recarregue antes de arquivar")
        data = json.loads(content.decode("utf-8"))
        data["archived"] = True
        new_content = json.dumps(data, indent=2, ensure_ascii=False)
        _atomic_write(path, new_content)
        self._activity(root, "topology-archive", {"id": data.get("id", topology_id)})
        return {"archived": True, "id": data.get("id", topology_id),
                "revision": _digest(path.read_bytes())}

    # ---------------------------------------------------------------- #
    # Routers — inspeção e dry-run do roteamento de memória e de modelos.
    # ---------------------------------------------------------------- #
    def routers(self, pid: str) -> dict[str, Any]:
        self._project(pid)
        return {
            "memory": {
                "implemented": True,
                "strategy": "heuristic",
                "kinds": ["structural", "semantic", "wiki"],
                "description": "Roteia consultas por heurística: estrutural→Graphify, "
                               "semântico→Vector DB, humano/decisão→Wiki.",
            },
            "model": {
                "implemented": True,
                "strategy": "simple-shuffle",
                "aliases": ["fast", "smart", "embed"],
                "fallbacks": {"smart": ["fast"]},
                "description": "Roteamento de modelos via LiteLLM com fallback declarado.",
            },
        }

    def router_dry_run(self, pid: str, router_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._project(pid)
        payload = payload or {}
        if router_name == "memory":
            query = str(payload.get("query") or "")
            return {"router": "memory", "query": query, "selected": _route_memory_kind(query)}
        if router_name == "model":
            alias = str(payload.get("alias") or "smart")
            fallbacks = {"smart": ["fast"]}
            return {"router": "model", "alias": alias, "selected": alias,
                    "fallbacks": fallbacks.get(alias, [])}
        raise UiError(f"Router desconhecido: {router_name}")
    # ---------------------------------------------------------------- #
    # Benchmark — experimentos locais reprodutíveis sobre benchmark.py
    # (BenchmarkStore + helpers intactos). Suites são YAML versionável em
    # <root>/benchmarks/; modelos/perfis/comparações/execuções ficam no
    # SQLite <root>/.harness/benchmarks/. Nada altera o projeto no modo lógico.
    # ---------------------------------------------------------------- #
    def _bench_store(self, root: Path) -> "bench.BenchmarkStore":
        return bench.BenchmarkStore(root)

    def benchmark_suites(self, pid: str) -> list[dict[str, Any]]:
        _, root, _, _ = self._project(pid)
        suites: list[dict[str, Any]] = []
        for path in sorted(bench.suite_dir(root).glob("*.yaml")):
            try:
                data = bench.read_suite(root, path.stem)
            except bench.BenchmarkError:
                continue
            suites.append({"id": path.stem, "name": data.get("name", path.stem),
                           "cases": len(data.get("cases", [])), "revision": data.get("revision")})
        return suites

    def benchmark_suite(self, pid: str, name: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        try:
            return bench.read_suite(root, name)
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc

    def save_benchmark_suite(self, pid: str, name: str, content: str, revision: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        try:
            data = yaml.safe_load(content) or {}
            bench.validate_suite(data)
        except (yaml.YAMLError, bench.BenchmarkError) as exc:
            raise UiError(f"Suite inválida: {exc}") from exc
        path = bench.suite_dir(root) / f"{Path(name).stem}.yaml"
        if path.exists() and revision:
            current = bench.read_suite(root, path.stem)
            if current.get("revision") != revision:
                raise RevisionConflict("Suite alterada fora do painel; recarregue antes de salvar")
        _atomic_write(path, content)
        self._activity(root, "benchmark-suite", {"id": path.stem})
        return bench.read_suite(root, path.stem)

    def benchmark_models(self, pid: str) -> list[dict[str, Any]]:
        _, root, _, _ = self._project(pid)
        return self._bench_store(root).list("models")

    def save_benchmark_model(self, pid: str, payload: dict[str, Any]) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        if not payload.get("name"):
            raise UiError("Informe um nome para o modelo")
        store = self._bench_store(root)
        identifier = str(payload.get("id") or bench._id("model"))
        store.put("models", identifier, {**payload, "id": identifier})
        self._activity(root, "benchmark-model", {"id": identifier})
        return store.get("models", identifier)

    def benchmark_profiles(self, pid: str) -> list[dict[str, Any]]:
        _, root, _, _ = self._project(pid)
        store = self._bench_store(root)
        profiles = store.list("profiles")
        if not profiles:
            store.put("profiles", _DEFAULT_BENCHMARK_PROFILE["id"], dict(_DEFAULT_BENCHMARK_PROFILE))
            profiles = store.list("profiles")
        return profiles

    def save_benchmark_profile(self, pid: str, payload: dict[str, Any]) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        if not payload.get("name"):
            raise UiError("Informe um nome para o perfil")
        store = self._bench_store(root)
        identifier = str(payload.get("id") or bench._id("profile"))
        store.put("profiles", identifier, {**payload, "id": identifier})
        self._activity(root, "benchmark-profile", {"id": identifier})
        return store.get("profiles", identifier)

    def benchmark_comparisons(self, pid: str) -> list[dict[str, Any]]:
        _, root, _, _ = self._project(pid)
        return self._bench_store(root).list("comparisons")

    def save_benchmark_comparison(self, pid: str, payload: dict[str, Any]) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        if not payload.get("suiteId") or not payload.get("variants"):
            raise UiError("A comparação precisa de uma suite e ao menos uma variante")
        store = self._bench_store(root)
        identifier = str(payload.get("id") or bench._id("cmp"))
        state = str(payload.get("state") or "draft")
        store.put("comparisons", identifier, {**payload, "id": identifier}, state)
        self._activity(root, "benchmark-comparison", {"id": identifier})
        return store.get("comparisons", identifier)

    def clone_benchmark_comparison(self, pid: str, comparison_id: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        store = self._bench_store(root)
        try:
            original = store.get("comparisons", comparison_id)
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc
        identifier = bench._id("cmp")
        clone = {**original, "id": identifier, "state": "draft",
                 "name": f"{original.get('name', comparison_id)} (cópia)"}
        store.put("comparisons", identifier, clone, "draft")
        return store.get("comparisons", identifier)

    def benchmark_estimate(self, pid: str, comparison_id: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        store = self._bench_store(root)
        try:
            comparison = store.get("comparisons", comparison_id)
            suite = bench.read_suite(root, comparison["suiteId"])
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc
        cases = suite.get("cases", [])
        variants = comparison.get("variants", [])
        passes = int(comparison.get("repetitions", 1)) + int(comparison.get("warmups", 0))
        calls = len(variants) * len(cases) * passes
        models = {item["id"]: item for item in store.list("models")}
        estimated = 0.0
        for variant in variants:
            model = models.get(variant.get("modelId"), {})
            pricing = model.get("pricing", {}) or {}
            for case in cases:
                usage = bench.Usage(bench.token_estimate(str(case.get("input", ""))),
                                    int(model.get("maxTokens", 400)))
                estimated += bench.cost(usage, pricing) * passes
        limits = comparison.get("limits") or {"maxCost": 2, "maxTokens": 20000,
                                              "maxCalls": 30, "maxDurationSeconds": 900}
        return {"calls": calls, "estimatedCost": round(estimated, 6), "limits": limits,
                "variants": len(variants), "cases": len(cases)}

    def run_benchmark(self, pid: str, comparison_id: str, confirm_physical: bool = False) -> dict[str, Any]:
        _, root, _, env = self._project(pid)
        store = self._bench_store(root)
        try:
            comparison = store.get("comparisons", comparison_id)
            suite = bench.read_suite(root, comparison["suiteId"])
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc
        models = {item["id"]: item for item in store.list("models")}
        profiles = {item["id"]: item for item in store.list("profiles")}
        variants = comparison.get("variants", [])
        if not variants:
            raise UiError("A comparação não tem variantes")
        physical = any(profiles.get(v.get("profileId"), {}).get("mode") == "physical" for v in variants)
        if physical and not confirm_physical:
            raise UiError("Perfil físico altera serviços e exige confirmação explícita (confirmPhysical)")
        run_id = store.create_run(comparison_id, {"comparisonId": comparison_id, "state": "queued"})

        def work(emit):
            cases = suite.get("cases", [])
            limits = comparison.get("limits") or {}
            passes = int(comparison.get("warmups", 0)) + int(comparison.get("repetitions", 1))
            warmups = int(comparison.get("warmups", 0))
            weights = _DEFAULT_BENCHMARK_WEIGHTS
            for variant in variants:
                candidate = profiles.get(variant.get("profileId"), {}).get("weights")
                if candidate:
                    weights = candidate
            store.update_run(run_id, "running", {"comparisonId": comparison_id, "state": "running"})
            results: list[dict[str, Any]] = []
            calls, spent = 0, 0.0
            stopped = False
            for variant in variants:
                if stopped:
                    break
                model = models.get(variant.get("modelId"), {})
                pricing = model.get("pricing", {}) or {}
                system = str(comparison.get("system", ""))
                executor = str(model.get("executor", "harness") or "harness")
                for rep in range(passes):
                    warmup = rep < warmups
                    for case in cases:
                        if limits.get("maxCalls") and calls >= int(limits["maxCalls"]):
                            emit({"type": "benchmark", "phase": "limit", "limit": "maxCalls"}); stopped = True; break
                        emit({"type": "benchmark", "phase": "call", "variant": variant.get("id"),
                              "case": case.get("id"), "warmup": warmup})
                        try:
                            if executor in {"harness", "litellm", ""}:
                                text, usage, latency = bench.run_litellm(model, str(case.get("input", "")), system, env)
                            else:
                                text, usage, latency = bench.run_external(executor, model, str(case.get("input", "")), root)
                            quality, checks = bench.objective(case, text)
                            success = True
                        except Exception as exc:
                            text, usage, latency = "", bench.Usage(), 0.0
                            quality, checks, success = 0.0, [f"error:{redact(str(exc))}"], False
                        money = bench.cost(usage, pricing)
                        calls += 1
                        if not warmup:
                            spent += money
                        row = {"variantId": variant.get("id"), "caseId": case.get("id"), "warmup": warmup,
                               "quality": quality, "cost": money, "latencyMs": latency,
                               "tokens": usage.input + usage.output, "success": success,
                               "checks": checks, "confidence": usage.confidence}
                        results.append(row)
                        store.add_result(run_id, row)
                        if limits.get("maxCost") and spent > float(limits["maxCost"]):
                            emit({"type": "benchmark", "phase": "limit", "limit": "maxCost"}); stopped = True; break
                    if stopped:
                        break
            summary = bench.aggregate(results, weights)
            payload = {"comparisonId": comparison_id, "state": "completed", "summary": summary,
                       "baseline": comparison.get("baseline"), "calls": calls, "cost": round(spent, 6)}
            store.update_run(run_id, "completed", payload)
            store.put("comparisons", comparison_id, comparison, "completed")
            self._activity(root, "benchmark-run", {"comparisonId": comparison_id, "runId": run_id})
            return {**payload, "runId": run_id}

        job = self.jobs.submit(pid, "benchmark", work)
        return {**job, "runId": run_id, "comparisonId": comparison_id}

    def benchmark_run(self, pid: str, run_id: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        try:
            return self._bench_store(root).run(run_id)
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc

    def cancel_benchmark(self, pid: str, run_id: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        store = self._bench_store(root)
        try:
            run = store.run(run_id)
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc
        if run.get("state") in {"queued", "running"}:
            payload = {key: value for key, value in run.items() if key not in {"results", "id", "state"}}
            store.update_run(run_id, "cancelled", {**payload, "state": "cancelled"})
        return {"cancelled": True, "id": run_id, "state": "cancelled"}

    def benchmark_report(self, pid: str, run_id: str, format: str = "json") -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        try:
            run = self._bench_store(root).run(run_id)
        except bench.BenchmarkError as exc:
            raise UiError(str(exc)) from exc
        if format == "csv":
            import csv as _csv
            import io as _io
            fields = ["variantId", "caseId", "warmup", "quality", "cost", "latencyMs",
                      "tokens", "success", "confidence"]
            buffer = _io.StringIO()
            writer = _csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in run.get("results", []):
                writer.writerow(row)
            return {"format": "csv", "runId": run_id, "content": buffer.getvalue()}
        return {"format": "json", "runId": run_id, "run": run}

    def create_intent_plan(self, pid: str, intent: str, target: str) -> dict[str, Any]:
        """Planeja a ativação de um bloco sem escrever components.yaml."""
        _, root, spec, env = self._project(pid)
        if intent not in {"enable-block", "prepare-block", "enable-component", "disable-block", "disable-component"}:
            raise UiError("Intenção operacional inválida")
        if intent in {"enable-component", "disable-component"}:
            selected = {target} if spec.by_id(target) else set()
        else:
            definition = next((item for item in OPERATION_BLOCKS if item["id"] == target), None)
            selected = set(definition["components"]) if definition else set()
            selected.intersection_update({component.id for component in spec.components})
        if not selected:
            raise UiError("Bloco ou componente não encontrado")
        disabling = intent.startswith("disable")
        closure = self._disable_closure(spec, selected) if disabling else self._enable_closure(spec, selected)
        staged = self._spec_with_states(spec, disabled_ids=closure if disabling else set(), enabled_ids=set() if disabling else closure)
        checks = run_doctor(staged, root, env)
        plan = engine.plan(staged, root, env=env)
        missing = [asdict(check) for check in checks if check.status == "fail"]
        disabled = {component.id for component in spec.components if not component.enabled}
        enabled = {component.id for component in spec.components if component.enabled}
        response = self._cache_plan(pid, root, plan, enable_components=closure & disabled if not disabling else set(),
                                    disable_components=closure & enabled if disabling else set(), intent=intent, target=target)
        response["blockers"] = missing
        response["requiresAttention"] = bool(missing)
        response["includedComponents"] = sorted(closure)
        return response

    def apply(self, pid: str, plan_id: str) -> dict[str, Any]:
        cached = self.plan_tokens.get(plan_id)
        if not cached or cached["pid"] != pid or time.time() - cached["created"] > 300:
            raise UiError("Plano ausente ou expirado; gere um novo plano")
        _, root, spec, env = self._project(pid)
        if cached["revisions"] != self._revisions(root):
            raise UiError("O projeto mudou desde o plano; gere um novo plano")

        def work(emit):
            enabled = set(cached.get("enable_components", []))
            disabled = set(cached.get("disable_components", []))
            staged = self._spec_with_states(spec, enabled_ids=enabled, disabled_ids=disabled)
            managed = any(component.type == "service" and component.module.get("manage")
                          for component in staged.enabled())
            failures = ([asdict(check) for check in run_doctor(staged, root, env) if check.status == "fail"]
                        if managed else [])
            if failures:
                raise UiError("Preflight falhou: " + "; ".join(item["name"] for item in failures))
            issues = graph.validate(staged)
            if issues:
                raise UiError("Spec inválido: " + "; ".join(issues))
            if enabled or disabled:
                emit({"type": "spec", "phase": "updating", "enabled": sorted(enabled), "disabled": sorted(disabled)})
                self._write_component_states(root, {**{item: True for item in enabled}, **{item: False for item in disabled}})
                applied_spec = load_spec(root / "components.yaml")
            else:
                applied_spec = spec
            emit({"type": "apply", "phase": "validated"})
            plan = engine.apply(applied_spec, root, env=env, on_event=emit)
            self._activity(root, "apply", {"summary": plan.summary()})
            return self._plan_data(plan)

        return self.jobs.submit(pid, "apply", work)

    def operate(self, pid: str, component_id: str, action: str) -> dict[str, Any]:
        _, root, spec, env = self._project(pid)

        def work(emit):
            emit({"type": "service", "component": component_id, "phase": action})
            result = engine.operate_service(spec, root, component_id, action, env)
            self._activity(root, "service", result)
            return result

        return self.jobs.submit(pid, f"service:{action}", work)

    def logs(self, pid: str, component_id: str, tail: int = 200) -> dict[str, Any]:
        _, root, spec, env = self._project(pid)
        component = spec.by_id(component_id)
        if component is None or component.type != "service":
            raise UiError("Componente de serviço inválido")
        provider = providers.get("service")
        resource = Resource(component_id, "service", component)
        ctx = Ctx(root, spec.clients, env)
        rendered = provider.desired(resource, ctx)
        return {"component": component_id, "content": redact(provider.logs(resource, rendered, ctx, tail))}

    def document(self, pid: str, name: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        if name not in DOCUMENTS:
            raise UiError("Documento não suportado")
        path = root / DOCUMENTS[name]
        content = path.read_text(encoding="utf-8") if path.exists() else ""
        return {"name": name, "path": DOCUMENTS[name], "content": content, "revision": _digest(content.encode("utf-8"))}

    def _validate_document(self, name: str, content: str) -> list[str]:
        if name == "components":
            try:
                data = yaml.safe_load(content) or {}
                spec = Spec(data.get("harness", {}), [Component.from_dict(item) for item in data.get("components", [])])
                return graph.validate(spec)
            except (yaml.YAMLError, SpecError, TypeError) as exc:
                return [str(exc)]
        if name in {"litellm", "compose"}:
            try:
                yaml.safe_load(content)
            except yaml.YAMLError as exc:
                return [str(exc)]
        return []

    def save_document(self, pid: str, name: str, content: str, revision: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        if name not in DOCUMENTS:
            raise UiError("Documento não suportado")
        path = root / DOCUMENTS[name]
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if _digest(current.encode("utf-8")) != revision:
            raise UiError("Documento alterado externamente; recarregue antes de salvar")
        issues = self._validate_document(name, content)
        if issues:
            raise UiError("Documento inválido: " + "; ".join(issues))
        _atomic_write(path, content)
        self._activity(root, "document", {"name": name})
        return self.document(pid, name)

    def toggle_component(self, pid: str, component_id: str, enabled: bool, revision: str) -> dict[str, Any]:
        document = self.document(pid, "components")
        if document["revision"] != revision:
            raise UiError("components.yaml mudou; recarregue antes de editar")
        lines = document["content"].splitlines(keepends=True)
        start = next((index for index, line in enumerate(lines)
                      if re.match(rf"\s*-\s+id:\s*{re.escape(component_id)}\s*$", line)), None)
        if start is None:
            raise UiError("Componente não encontrado")
        end = next((index for index in range(start + 1, len(lines)) if re.match(r"\s*-\s+id:\s*", lines[index])), len(lines))
        replacement = f"    enabled: {'true' if enabled else 'false'}\n"
        current = next((index for index in range(start + 1, end) if re.match(r"\s+enabled:\s*", lines[index])), None)
        if current is None:
            lines.insert(start + 1, replacement)
        else:
            lines[current] = replacement
        return self.save_document(pid, "components", "".join(lines), revision)

    def settings(self, pid: str) -> dict[str, Any]:
        _, root, spec, env = self._project(pid)
        example = root / "engine/stack/.env.example"
        names: list[str] = []
        if example.exists():
            names.extend(re.findall(r"^([A-Z][A-Z0-9_]*)=", example.read_text(encoding="utf-8"), re.M))
        names.extend(key for key in env if key.startswith("HARNESS_"))
        required = {key for component in spec.enabled() for key in component.module.get("required_env", [])}
        fields = []
        for name in sorted(set(names)):
            value = env.get(name, "")
            secret = is_secret_name(name, value)
            fields.append({"name": name, "secret": secret, "configured": bool(value) and "change-me" not in value.lower(),
                           "required": name in required, "value": None if secret else value})
        return {"fields": fields}

    def save_settings(self, pid: str, changes: dict[str, str]) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        if not changes:
            return self.settings(pid)
        for name, value in changes.items():
            if not re.match(r"^[A-Z][A-Z0-9_]*$", name) or "\n" in value or "\r" in value:
                raise UiError("Configuração inválida")
        path = root / "engine/stack/.env"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        pending = dict(changes)
        updated: list[str] = []
        for line in lines:
            match = re.match(r"^([A-Z][A-Z0-9_]*)=(.*)$", line)
            if match and match.group(1) in pending:
                updated.append(f"{match.group(1)}={pending.pop(match.group(1))}")
            else:
                updated.append(line)
        updated.extend(f"{name}={value}" for name, value in pending.items())
        _atomic_write(path, "\n".join(updated).rstrip() + "\n")
        self._activity(root, "settings", {"changed": sorted(changes)})
        return self.settings(pid)

    @staticmethod
    def generate_secret(kind: str) -> str:
        if kind == "hex64":
            return secrets.token_hex(32)
        return secrets.token_urlsafe(32)

    @contextmanager
    def _project_core(self, root: Path, env: dict[str, str]):
        candidate = root if (root / "core_lib").is_dir() else root / "engine/examples/demo-project"
        if not (candidate / "core_lib").is_dir():
            raise UiError("Projeto não possui core_lib de memória")
        with self._memory_lock:
            before = {key: os.environ.get(key) for key in env if key.startswith(("HARNESS_", "LITELLM_"))}
            os.environ.update({key: value for key, value in env.items() if key.startswith(("HARNESS_", "LITELLM_"))})
            sys.path.insert(0, str(candidate))
            for key in list(sys.modules):
                if key == "core_lib" or key.startswith("core_lib."):
                    sys.modules.pop(key, None)
            try:
                yield
            finally:
                sys.path.remove(str(candidate))
                for key, value in before.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def index_memory(self, pid: str, root_path: str, force: bool) -> dict[str, Any]:
        _, root, _, env = self._project(pid)
        raw_target = Path(root_path).expanduser()
        target = raw_target.resolve() if raw_target.is_absolute() else (root / raw_target).resolve()
        if not target.exists() or not target.is_dir():
            raise UiError("Pasta de indexação inválida")

        def work(emit):
            emit({"type": "memory", "phase": "indexing", "root": str(target)})
            with self._project_core(root, env):
                indexer = importlib.import_module("core_lib.indexer")
                result = indexer.index_memory(target, force)
            self._activity(root, "memory-index", result)
            return result

        return self.jobs.submit(pid, "memory-index", work)

    def recall(self, pid: str, query: str, kind: str, k: int) -> dict[str, Any]:
        if not query.strip():
            raise UiError("Informe uma consulta")
        _, root, _, env = self._project(pid)
        started = time.perf_counter()
        def rooted(value: str | None, fallback: str) -> str:
            raw = Path(value or fallback).expanduser()
            return str(raw.resolve() if raw.is_absolute() else (root / raw).resolve())

        with self._project_core(root, env):
            router = importlib.import_module("core_lib.memory_router")
            instance = router.MemoryRouter(rooted(env.get("HARNESS_CODE_ROOT"), "."),
                                           rooted(env.get("HARNESS_CORPUS"), "."),
                                           rooted(env.get("HARNESS_VAULT"), "."))
            result = instance.recall(query, kind, max(1, min(k, 20)))
        result["latencyMs"] = round((time.perf_counter() - started) * 1000, 1)
        return redact(result)

    def observability(self, pid: str) -> dict[str, Any]:
        _, root, _, env = self._project(pid)
        host = "http://127.0.0.1:3000"
        public, secret = env.get("LANGFUSE_PUBLIC_KEY", ""), env.get("LANGFUSE_SECRET_KEY", "")
        now = datetime.now(timezone.utc)
        result: dict[str, Any] = {"available": False, "url": host, "windows": {}}
        if not public or not secret or "change-me" in secret.lower():
            result["error"] = "Credenciais Langfuse não configuradas"
            return result
        token = base64.b64encode(f"{public}:{secret}".encode()).decode()
        headers = {"Authorization": f"Basic {token}"}
        try:
            for label, hours in (("24h", 24), ("7d", 24 * 7)):
                query = urllib.parse.urlencode({
                    "fromStartTime": (now - timedelta(hours=hours)).isoformat(),
                    "toStartTime": now.isoformat(), "limit": 100, "fields": "core,basic,usage,metrics,model",
                })
                request = urllib.request.Request(f"{host}/api/public/v2/observations?{query}", headers=headers)
                with urllib.request.urlopen(request, timeout=4) as response:  # noqa: S310
                    observations = json.load(response).get("data", [])
                models: dict[str, dict[str, float]] = {}
                cost = tokens = latency = 0.0
                for item in observations:
                    model = item.get("providedModelName") or "desconhecido"
                    usage = item.get("usageDetails") or {}
                    item_cost = float(item.get("totalCost") or usage.get("totalCost") or 0)
                    item_tokens = float(item.get("totalUsage") or usage.get("total") or 0)
                    item_latency = float(item.get("latency") or 0)
                    record = models.setdefault(model, {"requests": 0, "cost": 0.0, "tokens": 0.0})
                    record["requests"] += 1; record["cost"] += item_cost; record["tokens"] += item_tokens
                    cost += item_cost; tokens += item_tokens; latency += item_latency
                result["windows"][label] = {"requests": len(observations), "tokens": tokens,
                                              "cost": cost, "avgLatency": latency / len(observations) if observations else 0,
                                              "models": models}
            result["available"] = True
        except Exception as exc:
            result["error"] = redact(str(exc))
        return result

    def template_catalog(self) -> list[dict[str, Any]]:
        return [{key: value for key, value in template.items() if key != "components"}
                for template in TEMPLATES.values()]

    def _template_components(self, root: Path, template_id: str) -> str:
        template = TEMPLATES.get(template_id)
        if template is None:
            raise UiError("Template não encontrado")
        source = yaml.safe_load((root / "components.yaml").read_text(encoding="utf-8")) or {}
        for component in source.get("components", []):
            component["enabled"] = component.get("id") in template["components"]
        return yaml.safe_dump(source, sort_keys=False, allow_unicode=True)

    @staticmethod
    def _template_target(value: str) -> Path:
        if not value.strip():
            raise UiError("Escolha uma pasta vazia para o template")
        target = Path(value).expanduser().resolve()
        if not target.is_absolute() or target.name in {"", ".", ".."}:
            raise UiError("Pasta de destino inválida")
        if not target.parent.is_dir():
            raise UiError("A pasta pai do destino precisa existir")
        if target.exists() and any(target.iterdir()):
            raise UiError("A pasta escolhida já contém arquivos")
        return target

    def preview_template(self, pid: str, template_id: str, target_value: str) -> dict[str, Any]:
        _, root, _, _ = self._project(pid)
        target = self._template_target(target_value)
        template = TEMPLATES.get(template_id)
        if template is None:
            raise UiError("Template não encontrado")
        files = ["components.yaml", "AGENTS.md", "README.md", "core_lib/"]
        if template_id != "essential":
            files.append("engine/stack/")
        return {"template": {key: value for key, value in template.items() if key != "components"},
                "target": str(target), "files": files,
                "components": sorted(template["components"]),
                "componentsPreview": self._template_components(root, template_id)}

    def create_template(self, pid: str, template_id: str, target_value: str) -> dict[str, Any]:
        preview = self.preview_template(pid, template_id, target_value)
        target = Path(preview["target"])
        template = TEMPLATES[template_id]
        _, root, _, _ = self._project(pid)
        starter = Path(__file__).parent.parent / "templates" / "starter"
        staging = target.parent / f".{target.name}.harness-{secrets.token_hex(4)}"
        if staging.exists():  # improvável, mas evita qualquer sobreposição acidental
            raise UiError("Não foi possível reservar a pasta temporária")
        try:
            staging.mkdir()
            _atomic_write(staging / "components.yaml", self._template_components(root, template_id))
            _atomic_write(staging / "AGENTS.md", "# AGENTS.md\n\nUse o Harness como fonte de regras, memória e ferramentas do projeto.\n")
            _atomic_write(staging / "README.md", "# " + template["title"] + "\n\n" + template["purpose"] + "\n")
            shutil.copytree(starter / "core_lib", staging / "core_lib")
            if template_id != "essential":
                shutil.copytree(starter / "stack", staging / "engine" / "stack")
            if target.exists():
                target.rmdir()
            staging.replace(target)
        except Exception as exc:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            raise UiError(f"Não foi possível criar o template: {redact(str(exc))}") from exc
        record = self.registry.register(target)
        self._activity(root, "template", {"template": template_id, "target": str(target)})
        return {"project": record, "template": template_id, "created": True}

    def _activity(self, root: Path, kind: str, payload: dict[str, Any]) -> None:
        path = root / ".harness/ui-activity.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(redact({"at": _now(), "kind": kind, "payload": payload}), ensure_ascii=False) + "\n")
