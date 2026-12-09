"""Despachante (dispatcher): escolhe quem executa cada cartão, sem chamar modelo.

Regras, todas por script:
- fila vazia não acorda ninguém;
- cartão com requer_aprovacao espera aprovação (aguardando-aprovacao);
- cartão 'privado' nunca vai para executor que usa API de terceiros;
- teto por execução = menor entre o que sobra do teto_usd do cartão e 2 dólares;
- cada execução gera ledger/runs/<id>-<n>.json (sem variável de ambiente).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .ledger import Card, Ledger, LedgerError, atomic_write, now_iso

MAX_RUN_USD = 2.0
DEFAULT_TIMEOUT = 30 * 60
CLAUDE_ALLOWED_TOOLS = "Read,Glob,Grep,Edit,Write"


@dataclass
class ExecResult:
    exit_code: int
    cost_usd: float | None = None
    session_id: str | None = None
    summary: str = ""
    is_error: bool = False
    command: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.is_error


Runner = Callable[..., subprocess.CompletedProcess]


def build_prompt(card: Card, pasta: Path) -> str:
    lines = [f"Você está executando o cartão {card.id} do quadro de tarefas HarnOS.",
             f"Título: {card['titulo']}", f"Objetivo: {card['objetivo']}"]
    if card["pronto_quando"]:
        lines.append("Pronto quando:")
        lines += [f"- {item}" for item in card["pronto_quando"]]
    if card["insumos"]:
        lines.append("Insumos (caminhos):")
        lines += [f"- {item}" for item in card["insumos"]]
    lines += [f"Trabalhe só dentro de {pasta}. Não apague arquivos.",
              "Ao terminar, responda com um resumo curto do que fez e onde."]
    return "\n".join(lines)


def extra_dirs(card: Card, pasta: Path | None) -> list[Path]:
    """Pastas dos insumos que ficam fora da pasta do cartão (só leitura pelo prompt)."""
    dirs: list[Path] = []
    base = (pasta or Path(".")).resolve()
    for item in card["insumos"] or []:
        path = Path(str(item)).expanduser()
        path = path if path.is_absolute() else base / path
        folder = (path if path.is_dir() else path.parent).resolve()
        if folder.exists() and not folder.is_relative_to(base) and folder not in dirs:
            dirs.append(folder)
    return dirs


def _short(cmd: list[str], prompt: str) -> list[str]:
    """Comando para o log: o prompt vira marcador (fica no cartão, não precisa repetir)."""
    return ["<prompt do cartão>" if part == prompt else part for part in cmd]


class Executor:
    name = ""
    uses_third_party_api = True

    def available(self) -> bool:
        return True

    def run(self, card: Card, pasta: Path, budget_usd: float) -> ExecResult:
        raise NotImplementedError


class ClaudeCodeExecutor(Executor):
    """claude -p na pasta do cartão, saída JSON, teto por execução, ferramentas restritas.

    Usa o login da assinatura (sem --bare). Flags conferidas no claude 2.1.334.
    """
    name = "claude-code"

    def __init__(self, runner: Runner = subprocess.run, binary: str = "claude",
                 allowed_tools: str = CLAUDE_ALLOWED_TOOLS, timeout: int = DEFAULT_TIMEOUT):
        self.runner, self.binary = runner, binary
        self.allowed_tools, self.timeout = allowed_tools, timeout

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def command(self, card: Card, prompt: str, budget_usd: float,
                pasta: Path | None = None) -> list[str]:
        cmd = [self.binary, "-p", prompt, "--output-format", "json",
               "--max-budget-usd", f"{budget_usd:.2f}",
               "--permission-mode", "dontAsk", "--allowedTools", self.allowed_tools]
        for extra in extra_dirs(card, pasta):
            cmd += ["--add-dir", str(extra)]
        if card["session_id"]:
            cmd += ["--resume", str(card["session_id"])]
        return cmd

    def run(self, card: Card, pasta: Path, budget_usd: float) -> ExecResult:
        prompt = build_prompt(card, pasta)
        cmd = self.command(card, prompt, budget_usd, pasta)
        proc = self.runner(cmd, cwd=pasta, capture_output=True, text=True, timeout=self.timeout)
        result = ExecResult(proc.returncode, command=_short(cmd, prompt))
        try:
            data = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            result.summary = (proc.stderr or proc.stdout or "")[-500:]
            result.is_error = True
            return result
        result.cost_usd = data.get("total_cost_usd")
        result.session_id = data.get("session_id")
        result.is_error = bool(data.get("is_error")) or data.get("subtype") not in (None, "success")
        result.summary = str(data.get("result") or data.get("subtype") or "")[:2000]
        return result


class CodexExecutor(Executor):
    """codex exec na pasta do cartão (sandbox workspace-write, saída JSONL). Sem custo em US$."""
    name = "codex"

    def __init__(self, runner: Runner = subprocess.run, binary: str = "codex",
                 timeout: int = DEFAULT_TIMEOUT):
        self.runner, self.binary, self.timeout = runner, binary, timeout

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def run(self, card: Card, pasta: Path, budget_usd: float) -> ExecResult:
        prompt = build_prompt(card, pasta)
        cmd = [self.binary, "exec", "--json", "--sandbox", "workspace-write",
               "--skip-git-repo-check", "-C", str(pasta), prompt]
        proc = self.runner(cmd, cwd=pasta, capture_output=True, text=True, timeout=self.timeout)
        result = ExecResult(proc.returncode, command=_short(cmd, prompt))
        last = ""
        for line in (proc.stdout or "").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                result.session_id = event.get("thread_id") or result.session_id
                item = event.get("item") or {}
                if isinstance(item, dict) and item.get("type") == "agent_message":
                    last = str(item.get("text") or last)
        result.summary = (last or proc.stderr or "")[-2000:]
        return result


class ScriptExecutor(Executor):
    """Roda só comandos de ledger/scripts-permitidos.yaml (lista de argv, sem shell)."""
    name = "script"
    uses_third_party_api = False

    def __init__(self, allowlist_path: Path, runner: Runner = subprocess.run,
                 timeout: int = DEFAULT_TIMEOUT):
        self.allowlist_path, self.runner, self.timeout = allowlist_path, runner, timeout

    def allowlist(self) -> dict[str, Any]:
        if not self.allowlist_path.exists():
            return {}
        data = yaml.safe_load(self.allowlist_path.read_text(encoding="utf-8")) or {}
        return data.get("scripts") or {}

    def run(self, card: Card, pasta: Path, budget_usd: float) -> ExecResult:
        entry = self.allowlist().get(card["script"])
        if not entry or not isinstance(entry.get("comando"), list):
            return ExecResult(126, summary=f"script fora da lista permitida: {card['script']}",
                              is_error=True)
        cmd = [str(part) for part in entry["comando"]]
        proc = self.runner(cmd, cwd=pasta, capture_output=True, text=True,
                           timeout=int(entry.get("timeout", self.timeout)))
        return ExecResult(proc.returncode, cost_usd=0.0, command=cmd,
                          summary=((proc.stdout or "") + (proc.stderr or ""))[-2000:])


@dataclass
class StepResult:
    action: str  # idle | held | blocked | executed | failed | skipped
    card_id: str | None = None
    detail: str = ""


class Dispatcher:
    def __init__(self, project: str | Path, executors: dict[str, Executor] | None = None,
                 ledger: Ledger | None = None):
        self.project = Path(project).resolve()
        self.ledger = ledger or Ledger.for_project(self.project)
        self.executors = executors or {
            "claude-code": ClaudeCodeExecutor(),
            "codex": CodexExecutor(),
            "script": ScriptExecutor(self.ledger.root / "scripts-permitidos.yaml"),
        }

    def _pasta(self, card: Card) -> Path:
        pasta = Path(str(card["pasta"] or "."))
        return pasta if pasta.is_absolute() else self.project / pasta

    def _abs(self, item: str) -> str:
        path = Path(str(item)).expanduser()
        return str(path if path.is_absolute() else (self.project / path).resolve())

    def candidates(self) -> list[Card]:
        return [c for c in self.ledger.list() if c.status in ("novo", "pronto")]

    def step(self) -> StepResult:
        """Um passo: pega o primeiro cartão elegível. Sem cartão, não chama nada."""
        for card in self.candidates():
            lock = self.ledger.lock(card.id)
            if not lock.acquire():
                continue
            try:
                card = self.ledger.get(card.id)  # relê com a trava na mão
                if card.status not in ("novo", "pronto"):
                    continue
                return self._handle(card)
            finally:
                lock.release()
        return StepResult("idle")

    def _fail(self, card: Card, reason: str) -> StepResult:
        card.data["motivo"] = reason
        self.ledger.transition(card, "falhou", note=reason)
        return StepResult("blocked", card.id, reason)

    def _handle(self, card: Card) -> StepResult:
        if card["requer_aprovacao"] and not card["aprovado"]:
            self.ledger.transition(card, "aguardando-aprovacao", note="requer aprovação")
            return StepResult("held", card.id, "aguardando aprovação")
        executor = self.executors.get(card["executor"])
        if executor is None or not executor.available():
            return self._fail(card, f"executor indisponível: {card['executor']}")
        if card["classe_dado"] == "privado" and executor.uses_third_party_api:
            return self._fail(card, f"dado privado não vai para {executor.name} (API de terceiros); "
                                    "falta executor local")
        remaining = card.remaining_budget()
        if executor.uses_third_party_api and remaining <= 0:
            return self._fail(card, "teto_usd esgotado")
        budget = round(min(remaining, MAX_RUN_USD), 2)
        pasta = self._pasta(card)
        if not pasta.is_dir():
            return self._fail(card, f"pasta não existe: {pasta}")

        if card.status == "novo":
            self.ledger.transition(card, "pronto")
        self.ledger.transition(card, "executando", note=f"{executor.name}, teto US$ {budget:.2f}")
        card.data["tentativas"] = int(card["tentativas"] or 0) + 1
        started = time.monotonic()
        # Insumos relativos partem da raiz do projeto; o executor recebe caminhos absolutos.
        run_card = Card({**card.data, "insumos": [self._abs(i) for i in card["insumos"] or []]},
                        card.history)
        try:
            result = executor.run(run_card, pasta, budget)
        except (subprocess.TimeoutExpired, OSError) as exc:
            result = ExecResult(124, summary=f"{type(exc).__name__}: {exc}", is_error=True)
        duration = round(time.monotonic() - started, 2)

        cost = float(result.cost_usd or 0.0)
        card.data["custo_usd"] = round(float(card["custo_usd"] or 0) + cost, 6)
        if result.session_id:
            card.data["session_id"] = result.session_id
        run_path = self.ledger.write_run(card, {
            "cartao": card.id, "executor": executor.name, "tentativa": card["tentativas"],
            "comando": result.command, "pasta": str(pasta), "inicio": now_iso(),
            "duracao_s": duration, "custo_usd": result.cost_usd, "teto_execucao_usd": budget,
            "codigo_saida": result.exit_code, "erro": result.is_error,
            "session_id": result.session_id, "resumo": result.summary[:1000],
        })
        cost_note = f"US$ {cost:.4f}" if result.cost_usd is not None else "custo não informado"
        note = f"saída {result.exit_code}, {duration}s, {cost_note}, log {run_path.name}"
        if result.ok:
            card.data.pop("motivo", None)
            self.ledger.transition(card, "feito", note=note)
            return StepResult("executed", card.id, note)
        if card["tentativas"] >= int(card["max_tentativas"] or 1) or card.remaining_budget() <= 0:
            card.data["motivo"] = result.summary[:300] or "falhou"
            self.ledger.transition(card, "falhou", note=note)
        else:
            self.ledger.transition(card, "pronto", note=f"nova tentativa depois: {note}")
        return StepResult("failed", card.id, note)

    def run(self, interval: float = 60, max_cycles: int | None = None,
            sleep: Callable[[float], None] = time.sleep,
            on_step: Callable[[StepResult], None] | None = None,
            agenda: Agenda | None = None) -> int:
        agenda = agenda or Agenda(self.ledger)
        cycles = 0
        while max_cycles is None or cycles < max_cycles:
            agenda.tick()
            result = self.step()
            if on_step:
                on_step(result)
            cycles += 1
            if result.action == "idle" and (max_cycles is None or cycles < max_cycles):
                sleep(interval)
        return cycles


class Agenda:
    """ledger/agenda.yaml: entradas {id, cron, cartao: {...campos...}} criam cartões."""

    def __init__(self, ledger: Ledger, clock: Callable[[], datetime] | None = None):
        self.ledger = ledger
        self.path = ledger.root / "agenda.yaml"
        self.state_path = ledger.root / "agenda-estado.json"
        self.clock = clock or (lambda: datetime.now().astimezone())

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        return [e for e in data.get("entradas") or [] if isinstance(e, dict)]

    def tick(self) -> list[Card]:
        entries = self.entries()
        if not entries:
            return []
        from croniter import croniter

        now = self.clock()
        state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        created = []
        for entry in entries:
            key = str(entry.get("id") or entry.get("cron"))
            if not croniter.is_valid(str(entry.get("cron", ""))):
                continue
            last = state.get(key)
            if last is None:  # primeira vez: marca agora, sem disparar atrasados
                state[key] = now.isoformat()
                continue
            due = croniter(entry["cron"], datetime.fromisoformat(last)).get_next(datetime)
            if due <= now:
                fields = dict(entry.get("cartao") or {})
                fields.setdefault("titulo", f"agenda {key}")
                fields["origem"] = f"agenda:{key}:{due.isoformat()}"
                try:
                    created.append(self.ledger.create(**fields))
                except LedgerError:
                    pass
                state[key] = now.isoformat()
        atomic_write(self.state_path, json.dumps(state, indent=2))
        return created


def import_fila(ledger: Ledger, fila_path: str | Path, executor: str = "claude-code",
                pasta: str = ".", teto_usd: float = 0.5) -> list[Card]:
    """Cada linha '- [ ] ...' do FILA.md vira cartão 'novo' com aprovação exigida.

    Não altera o FILA.md. Linha já importada (mesma origem) é pulada.
    """
    path = Path(fila_path)
    known = {c["origem"] for c in ledger.list() if c["origem"]}
    created = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("- [ ] "):
            continue
        text = stripped[6:].strip()
        origem = f"{path.name}:{text[:120]}"
        if origem in known:
            continue
        title = text.split(":", 1)[0].strip()[:80] or text[:80]
        created.append(ledger.create(
            titulo=title, objetivo=text, executor=executor, pasta=pasta, teto_usd=teto_usd,
            requer_aprovacao=True, origem=origem,
            insumos=[str(path)]))
        known.add(origem)
    return created
