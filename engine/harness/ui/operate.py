"""Operação do HarnOS pelo painel: quadro, despachante, modelos e custos, agentes.

Reaproveita harness.ledger, harness.dispatcher e harness.keys (sem lógica duplicada).
Ações que custam dinheiro ou executam algo exigem {"confirm": true}.
"""
from __future__ import annotations

import json
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from ..dispatcher import Agenda, Dispatcher
from ..keys import GatewayKeys, KeysError, default_keys_dir
from ..ledger import STATUSES, Ledger, LedgerError
from ..providers.agent import AgentConfigError, check_image

SYSTEMD_UNIT = "harnos-dispatcher.service"
AGENT_LAYER = "agentes"
# O que falta para ligar cada peça, além de dependências (decisões do Gilson).
AGENT_REQUIREMENTS = {
    "agent-frontdoor": ["número de WhatsApp dedicado ao agente", "imagem do OpenClaw com versão"],
    "agent-worker": ["versão fixada da imagem do Hermes"],
    "egress-proxy": ["serviço do proxy no compose e lista de destinos permitidos"],
    "actuators": ["scripts de publicação em ledger/scripts-permitidos.yaml"],
    "memory-curator": ["entrada semanal em ledger/agenda.yaml"],
    "skills-registry": ["pasta skills/ no projeto"],
}
CARD_FIELDS = ("titulo", "objetivo", "pronto_quando", "insumos", "executor", "pasta", "script",
               "classe_dado", "teto_usd", "requer_aprovacao", "max_tentativas")


class OperateError(ValueError):
    pass


def _require_confirm(payload: dict[str, Any] | None, what: str) -> None:
    if not (payload or {}).get("confirm"):
        raise OperateError(f"{what} exige confirmação explícita (confirm: true)")


class DispatcherProcess:
    """Despachante como processo filho do painel, ou a unidade systemd se instalada."""

    def __init__(self, runner=subprocess.run, popen=subprocess.Popen):
        self.runner, self.popen = runner, popen
        self._procs: dict[str, Any] = {}
        self._lock = threading.Lock()

    @staticmethod
    def systemd_installed() -> bool:
        unit = Path.home() / ".config/systemd/user" / SYSTEMD_UNIT
        return unit.exists() and shutil.which("systemctl") is not None

    def _systemctl(self, *args: str) -> subprocess.CompletedProcess:
        return self.runner(["systemctl", "--user", *args, SYSTEMD_UNIT],
                           capture_output=True, text=True, timeout=20)

    def state(self, root: Path) -> dict[str, Any]:
        if self.systemd_installed():
            active = self._systemctl("is-active").stdout.strip() == "active"
            return {"running": active, "mode": "systemd", "pid": None}
        with self._lock:
            proc = self._procs.get(str(root))
            running = proc is not None and proc.poll() is None
            return {"running": running, "mode": "processo", "pid": proc.pid if running else None}

    def start(self, root: Path, interval: int = 60) -> dict[str, Any]:
        if self.systemd_installed():
            self._systemctl("start")
            return self.state(root)
        with self._lock:
            proc = self._procs.get(str(root))
            if proc is None or proc.poll() is not None:
                log = (root / "ledger").resolve()
                log.mkdir(parents=True, exist_ok=True)
                out = open(log / "dispatcher.log", "a", encoding="utf-8")  # noqa: SIM115
                self._procs[str(root)] = self.popen(
                    [sys.executable, "-m", "harness.cli", "--project", str(root), "dispatch", "run",
                     "--intervalo", str(int(interval))],
                    cwd=str(root), stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        return self.state(root)

    def stop(self, root: Path) -> dict[str, Any]:
        if self.systemd_installed():
            self._systemctl("stop")
            return self.state(root)
        with self._lock:
            proc = self._procs.pop(str(root), None)
        if proc is not None and proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
        return self.state(root)

    def stop_all(self) -> None:
        for key in list(self._procs):
            self.stop(Path(key))


class Operate:
    def __init__(self, control, process: DispatcherProcess | None = None,
                 dispatcher_factory=None, http=None):
        self.control = control
        self.process = process or DispatcherProcess()
        self.dispatcher_factory = dispatcher_factory or (lambda root: Dispatcher(root))
        self.http = http or _http_json

    def _root(self, pid: str) -> tuple[Path, Any, dict[str, str]]:
        _, root, spec, env = self.control._project(pid)
        return root, spec, env

    def _ledger(self, pid: str) -> Ledger:
        return Ledger.for_project(self._root(pid)[0])

    # --- resumo / aprovações ----------------------------------------------------------
    def summary(self, pid: str) -> dict[str, Any]:
        root, _, _ = self._root(pid)
        cards = Ledger.for_project(root).list()
        counts = {status: 0 for status in STATUSES}
        for card in cards:
            counts[card.status] = counts.get(card.status, 0) + 1
        return {"approvals": counts["aguardando-aprovacao"], "counts": counts,
                "dispatcher": self.process.state(root)}

    # --- quadro -------------------------------------------------------------------------
    def tasks(self, pid: str, status: str | None = None) -> dict[str, Any]:
        cards = self._ledger(pid).list(status or None)
        return {"cards": [{**c.data, "historico": c.history} for c in cards],
                "statuses": list(STATUSES)}

    def task(self, pid: str, card_id: str) -> dict[str, Any]:
        ledger = self._ledger(pid)
        try:
            card = ledger.get(card_id)
        except LedgerError as exc:
            raise OperateError(str(exc)) from exc
        runs = sorted(ledger.runs_dir.glob(f"{card_id}-*.json"))
        return {**card.data, "historico": card.history,
                "execucoes": [json.loads(p.read_text(encoding="utf-8")) for p in runs]}

    def create_task(self, pid: str, payload: dict[str, Any]) -> dict[str, Any]:
        fields = {k: payload[k] for k in CARD_FIELDS if k in payload and payload[k] not in ("", None)}
        for key in ("pronto_quando", "insumos"):
            if isinstance(fields.get(key), str):
                fields[key] = [line.strip() for line in fields[key].splitlines() if line.strip()]
        if "teto_usd" in fields:
            fields["teto_usd"] = float(fields["teto_usd"])
        if not fields.get("titulo"):
            raise OperateError("Informe o título do cartão")
        fields.setdefault("objetivo", fields["titulo"])
        try:
            card = self._ledger(pid).create(**fields)
        except LedgerError as exc:
            raise OperateError(str(exc)) from exc
        return {**card.data, "historico": card.history}

    def task_action(self, pid: str, card_id: str, action: str) -> dict[str, Any]:
        ledger = self._ledger(pid)
        try:
            if action == "approve":
                card = ledger.approve(card_id, actor="painel")
            elif action == "cancel":
                card = ledger.cancel(card_id, actor="painel")
            elif action == "retry":  # falhou -> pronto (mandar de volta para a fila)
                card = ledger.get(card_id)
                card = ledger.transition(card, "pronto", actor="painel", note="reaberto no painel")
            else:
                raise OperateError("Ação não suportada")
        except LedgerError as exc:
            raise OperateError(str(exc)) from exc
        return {**card.data, "historico": card.history}

    # --- despachante -------------------------------------------------------------------
    def dispatcher(self, pid: str) -> dict[str, Any]:
        root, _, _ = self._root(pid)
        ledger = Ledger.for_project(root)
        runs = []
        for path in sorted(ledger.runs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime,
                           reverse=True)[:20]:
            data = json.loads(path.read_text(encoding="utf-8"))
            runs.append({k: data.get(k) for k in ("cartao", "executor", "tentativa", "inicio",
                                                  "duracao_s", "custo_usd", "codigo_saida", "erro")})
        return {**self.process.state(root), "runs": runs, "agenda": self.agenda(root),
                "systemdInstalado": self.process.systemd_installed()}

    @staticmethod
    def agenda(root: Path) -> list[dict[str, Any]]:
        agenda = Agenda(Ledger.for_project(root))
        entries = agenda.entries()
        if not entries:
            return []
        from croniter import croniter

        state = (json.loads(agenda.state_path.read_text()) if agenda.state_path.exists() else {})
        now = datetime.now().astimezone()
        result = []
        for entry in entries:
            key = str(entry.get("id") or entry.get("cron"))
            cron = str(entry.get("cron", ""))
            if not croniter.is_valid(cron):
                result.append({"id": key, "cron": cron, "proxima": None, "erro": "cron inválido"})
                continue
            base = datetime.fromisoformat(state[key]) if key in state else now
            nxt = croniter(cron, base).get_next(datetime)
            result.append({"id": key, "cron": cron, "proxima": nxt.isoformat(),
                           "titulo": (entry.get("cartao") or {}).get("titulo")})
        return result

    def dispatcher_toggle(self, pid: str, on: bool, payload: dict[str, Any] | None) -> dict[str, Any]:
        root, _, _ = self._root(pid)
        if on:
            _require_confirm(payload, "Ligar o despachante (pode executar cartões com custo)")
            return self.process.start(root, int((payload or {}).get("intervalo", 60)))
        return self.process.stop(root)

    def dispatcher_step(self, pid: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        _require_confirm(payload, "Rodar um passo do despachante (pode ter custo)")
        root, _, _ = self._root(pid)

        def work(emit):
            emit({"type": "dispatch", "phase": "running"})
            result = self.dispatcher_factory(root).step()
            return {"action": result.action, "cardId": result.card_id, "detail": result.detail}

        return self.control.jobs.submit(pid, "dispatch-step", work)

    # --- modelos e custos -----------------------------------------------------------------
    def models(self, pid: str) -> dict[str, Any]:
        root, _, env = self._root(pid)
        url = (env.get("HARNESS_LITELLM_URL") or "http://127.0.0.1:4000").rstrip("/")
        aliases: list[dict[str, Any]] = []
        live, error = False, None
        try:
            data = self.http("GET", f"{url}/model/info", env.get("LITELLM_MASTER_KEY", ""))
            for item in data.get("data", []):
                params = item.get("litellm_params") or {}
                tags = params.get("tags") or []
                aliases.append({"apelido": item.get("model_name"), "modelo": params.get("model"),
                                "local": "privado" in tags, "tags": tags})
            live = True
        except (OSError, ValueError, urllib.error.URLError) as exc:
            error = f"gateway fora do ar: {exc}"
            config = root / "engine/stack/litellm.yaml"
            cfg = yaml.safe_load(config.read_text(encoding="utf-8")) if config.exists() else {}
            for item in (cfg or {}).get("model_list") or []:
                params = item.get("litellm_params") or {}
                aliases.append({"apelido": item.get("model_name"), "modelo": params.get("model"),
                                "local": None, "tags": params.get("tags") or []})
        keys: list[dict[str, Any]] = []
        keys_error = None
        if live:
            try:
                keys = GatewayKeys(env).list()
            except KeysError as exc:
                keys_error = str(exc)
        return {"gatewayNoAr": live, "erro": error, "apelidos": aliases, "chaves": keys,
                "erroChaves": keys_error}

    def test_model(self, pid: str, alias: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        _require_confirm(payload, "Testar um apelido (chama o modelo)")
        _, _, env = self._root(pid)
        prompt = str((payload or {}).get("frase") or "Responda só: ok")[:500]
        key_file = default_keys_dir() / "painel.key"
        token = key_file.read_text().strip() if key_file.exists() else env.get("LITELLM_MASTER_KEY", "")
        url = (env.get("HARNESS_LITELLM_URL") or "http://127.0.0.1:4000").rstrip("/")
        body = {"model": alias, "max_tokens": 64, "messages": [{"role": "user", "content": prompt}]}
        if (payload or {}).get("privado"):
            body["metadata"] = {"tags": ["privado"]}
        started = time.monotonic()
        try:
            data = self.http("POST", f"{url}/v1/chat/completions", token, body)
        except (OSError, ValueError, urllib.error.URLError) as exc:
            raise OperateError(f"Falha ao chamar '{alias}': {exc}") from exc
        choice = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        return {"apelido": alias, "modelo": data.get("model"), "resposta": str(choice)[:1000],
                "latenciaMs": round((time.monotonic() - started) * 1000),
                "chave": "painel" if key_file.exists() else "master"}

    # --- agentes -----------------------------------------------------------------------------
    def agents(self, pid: str) -> dict[str, Any]:
        root, spec, _ = self._root(pid)
        enabled_ids = {c.id for c in spec.enabled()}
        provided = {token for c in spec.enabled() for token in c.provides} | enabled_ids
        result = []
        for comp in spec.components:
            if getattr(comp, "layer", None) != AGENT_LAYER and comp.type != "agent":
                continue
            missing = list(AGENT_REQUIREMENTS.get(comp.id, []))
            missing += [f"ligar '{token}'" for token in comp.consumes if token not in provided]
            if comp.type == "agent":
                try:
                    check_image(comp.module.get("image", ""))
                except AgentConfigError as exc:
                    missing.append(str(exc))
                key = comp.module.get("key_name") or comp.id
                if not (default_keys_dir() / f"{key}.key").exists():
                    missing.append(f"chave do gateway: harness keys create {key}")
            running = False
            if comp.enabled and comp.type == "agent":
                running = _compose_running(root / "agents" / comp.id / "docker-compose.yml")
            state = "rodando" if running else ("habilitado" if comp.enabled else "desligado")
            result.append({"id": comp.id, "tipo": comp.type, "papel": getattr(comp, "role", ""),
                           "ferramenta": getattr(comp, "tool", ""), "estado": state,
                           "falta": sorted(set(missing)) if not comp.enabled else [],
                           "impacto": getattr(comp, "disable_impact", "")})
        return {"agentes": result}


def _compose_running(compose_file: Path) -> bool:
    if not compose_file.exists() or not shutil.which("docker"):
        return False
    try:
        proc = subprocess.run(["docker", "compose", "-f", str(compose_file), "--profile", "agentes",
                               "ps", "-q"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(proc.stdout.strip())


def _http_json(method: str, url: str, token: str, body: dict | None = None,
               timeout: int = 120) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL local)
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ValueError(f"HTTP {exc.code}: {detail}") from exc


__all__ = ["Operate", "OperateError", "DispatcherProcess"]
