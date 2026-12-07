"""Quadro de tarefas (task-ledger): cartões em Markdown com cabeçalho YAML.

Estrutura na raiz do projeto:
    ledger/cards/<id>.md            cartão (cabeçalho YAML + histórico no corpo)
    ledger/agenda.yaml              entradas cron que criam cartões
    ledger/scripts-permitidos.yaml  comandos que o executor 'script' pode rodar
    ledger/runs/<id>-<n>.json       log de cada execução
    ledger/locks/<id>.lock          trava de cartão (um processo por vez)

Só o despachante muda status, exceto aprovar e cancelar (painel ou CLI).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

STATUSES = ("novo", "pronto", "executando", "feito",
            "aguardando-aprovacao", "falhou", "cancelado")
EXECUTORS = ("claude-code", "codex", "script")
DATA_CLASSES = ("publico", "privado")
TERMINAL = {"feito", "cancelado"}

TRANSITIONS: dict[str, set[str]] = {
    "novo": {"pronto", "executando", "aguardando-aprovacao", "falhou", "cancelado"},
    "pronto": {"executando", "aguardando-aprovacao", "falhou", "cancelado"},
    "aguardando-aprovacao": {"pronto", "cancelado"},
    "executando": {"feito", "pronto", "falhou", "cancelado"},
    "falhou": {"pronto", "cancelado"},
    "feito": set(),
    "cancelado": set(),
}
# Mudanças que pessoas (painel/CLI) podem fazer; o resto é do despachante.
USER_TRANSITIONS = {("aguardando-aprovacao", "pronto"), ("falhou", "pronto")}
USER_CANCELABLE = set(STATUSES) - TERMINAL - {"executando"}

FIELD_ORDER = ("id", "titulo", "objetivo", "pronto_quando", "insumos", "executor", "pasta",
               "script", "classe_dado", "teto_usd", "custo_usd", "requer_aprovacao", "aprovado",
               "status", "motivo", "session_id", "tentativas", "max_tentativas", "origem",
               "criado_em", "atualizado_em")
LOCK_STALE_SECONDS = 6 * 3600


class LedgerError(ValueError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class Card:
    data: dict[str, Any]
    history: list[str] = field(default_factory=list)

    def __getitem__(self, key: str) -> Any:
        return self.data.get(key)

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def status(self) -> str:
        return self.data["status"]

    def remaining_budget(self) -> float:
        return round(float(self.data.get("teto_usd") or 0) - float(self.data.get("custo_usd") or 0), 6)


def validate(data: dict[str, Any]) -> list[str]:
    errors = []
    for key in ("id", "titulo", "objetivo", "executor", "pasta", "status"):
        if not data.get(key):
            errors.append(f"campo obrigatório ausente: {key}")
    if data.get("status") not in STATUSES:
        errors.append(f"status inválido: {data.get('status')}")
    if data.get("executor") not in EXECUTORS:
        errors.append(f"executor inválido: {data.get('executor')} (use {', '.join(EXECUTORS)})")
    if data.get("classe_dado") not in DATA_CLASSES:
        errors.append(f"classe_dado inválida: {data.get('classe_dado')}")
    if data.get("executor") == "script" and not data.get("script"):
        errors.append("executor 'script' exige o campo script")
    try:
        if float(data.get("teto_usd", 0)) < 0:
            errors.append("teto_usd negativo")
    except (TypeError, ValueError):
        errors.append("teto_usd não é número")
    for key in ("pronto_quando", "insumos"):
        if not isinstance(data.get(key, []), list):
            errors.append(f"{key} deve ser lista")
    return errors


def render_card(card: Card) -> str:
    ordered = {k: card.data[k] for k in FIELD_ORDER if k in card.data}
    ordered.update({k: v for k, v in card.data.items() if k not in ordered})
    head = yaml.safe_dump(ordered, sort_keys=False, allow_unicode=True)
    body = "\n".join(f"- {line}" for line in card.history)
    return f"---\n{head}---\n\n## Histórico\n{body}\n"


def parse_card(text: str) -> Card:
    match = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not match:
        raise LedgerError("cartão sem cabeçalho YAML")
    data = yaml.safe_load(match.group(1)) or {}
    history = [ln[2:] for ln in match.group(2).splitlines() if ln.startswith("- ")]
    return Card(data, history)


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class CardLock:
    """Trava exclusiva por cartão (arquivo criado com O_EXCL). Trava velha é retomada."""

    def __init__(self, path: Path, stale_seconds: int = LOCK_STALE_SECONDS):
        self.path = path
        self.stale_seconds = stale_seconds
        self.held = False

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                except FileNotFoundError:
                    continue
                if age > self.stale_seconds:
                    self.path.unlink(missing_ok=True)
                    continue
                return False
            with os.fdopen(fd, "w") as fh:
                fh.write(json.dumps({"pid": os.getpid(), "desde": now_iso()}))
            self.held = True
            return True
        return False

    def release(self) -> None:
        if self.held:
            self.path.unlink(missing_ok=True)
            self.held = False

    def __enter__(self) -> CardLock:
        return self

    def __exit__(self, *exc) -> None:
        self.release()


class Ledger:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.cards_dir = self.root / "cards"
        self.runs_dir = self.root / "runs"
        self.locks_dir = self.root / "locks"

    @classmethod
    def for_project(cls, project: str | Path) -> Ledger:
        return cls(Path(project) / "ledger")

    # --- leitura -------------------------------------------------------------------
    def path(self, card_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", card_id or ""):
            raise LedgerError(f"id inválido: {card_id!r}")
        return self.cards_dir / f"{card_id}.md"

    def get(self, card_id: str) -> Card:
        path = self.path(card_id)
        if not path.exists():
            raise LedgerError(f"cartão não encontrado: {card_id}")
        return parse_card(path.read_text(encoding="utf-8"))

    def list(self, status: str | None = None) -> list[Card]:
        cards = []
        for path in sorted(self.cards_dir.glob("*.md")):
            try:
                card = parse_card(path.read_text(encoding="utf-8"))
            except (LedgerError, yaml.YAMLError):
                continue
            if status is None or card.status == status:
                cards.append(card)
        return sorted(cards, key=lambda c: (str(c["criado_em"] or ""), c.id))

    # --- escrita -------------------------------------------------------------------
    def save(self, card: Card) -> None:
        errors = validate(card.data)
        if errors:
            raise LedgerError("; ".join(errors))
        card.data["atualizado_em"] = now_iso()
        atomic_write(self.path(card.id), render_card(card))

    def next_id(self) -> str:
        numbers = [int(m.group(1)) for p in self.cards_dir.glob("T*.md")
                   if (m := re.fullmatch(r"T(\d+)\.md", p.name))]
        return f"T{(max(numbers) if numbers else 0) + 1:04d}"

    def create(self, **fields: Any) -> Card:
        stamp = now_iso()
        data: dict[str, Any] = {
            "pronto_quando": [], "insumos": [], "executor": "claude-code", "pasta": ".",
            "classe_dado": "publico", "teto_usd": 0.5, "custo_usd": 0.0,
            "requer_aprovacao": False, "aprovado": False, "status": "novo",
            "tentativas": 0, "max_tentativas": 2, "criado_em": stamp,
        }
        data.update({k: v for k, v in fields.items() if v is not None})
        with CardLock(self.locks_dir / "_novo.lock", stale_seconds=60) as lock:
            for _ in range(50):
                if lock.acquire():
                    break
                time.sleep(0.1)
            data["id"] = fields.get("id") or self.next_id()
            if self.path(data["id"]).exists():
                raise LedgerError(f"cartão já existe: {data['id']}")
            card = Card(data, [f"{stamp} criado ({data['executor']})"])
            self.save(card)
        return card

    def transition(self, card: Card, new: str, actor: str = "dispatcher",
                   note: str | None = None) -> Card:
        old = card.status
        if new not in STATUSES:
            raise LedgerError(f"status inválido: {new}")
        if new not in TRANSITIONS[old]:
            raise LedgerError(f"transição inválida: {old} -> {new}")
        if actor != "dispatcher":
            allowed = (old, new) in USER_TRANSITIONS or (new == "cancelado" and old in USER_CANCELABLE)
            if not allowed:
                raise LedgerError(f"só o despachante muda {old} -> {new}")
        card.data["status"] = new
        line = f"{now_iso()} {old} -> {new} ({actor})"
        card.history.append(f"{line}: {note}" if note else line)
        self.save(card)
        return card

    def approve(self, card_id: str, actor: str = "cli") -> Card:
        card = self.get(card_id)
        card.data["aprovado"] = True
        if card.status in ("aguardando-aprovacao", "falhou"):
            return self.transition(card, "pronto", actor, "aprovado")
        if card.status in ("novo", "pronto"):
            card.history.append(f"{now_iso()} aprovado antes de executar ({actor})")
            self.save(card)
            return card
        raise LedgerError(f"nada a aprovar em cartão '{card.status}'")

    def cancel(self, card_id: str, actor: str = "cli") -> Card:
        return self.transition(self.get(card_id), "cancelado", actor)

    def lock(self, card_id: str) -> CardLock:
        self.path(card_id)  # valida o id
        return CardLock(self.locks_dir / f"{card_id}.lock")

    def write_run(self, card: Card, payload: dict[str, Any]) -> Path:
        n = len(list(self.runs_dir.glob(f"{card.id}-*.json"))) + 1
        path = self.runs_dir / f"{card.id}-{n}.json"
        atomic_write(path, json.dumps(payload, indent=2, ensure_ascii=False))
        return path
