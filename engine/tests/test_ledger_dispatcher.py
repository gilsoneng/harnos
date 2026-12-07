"""Fase 3: quadro de tarefas, despachante (executores simulados) e agenda."""
import json
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from harness import cli
from harness.dispatcher import (
    Agenda,
    ClaudeCodeExecutor,
    CodexExecutor,
    Dispatcher,
    ExecResult,
    Executor,
    ScriptExecutor,
    import_fila,
)
from harness.ledger import CardLock, Ledger, LedgerError, parse_card, render_card


class FakeExecutor(Executor):
    def __init__(self, name="claude-code", result=None, third_party=True):
        self.name = name
        self.uses_third_party_api = third_party
        self.calls = []
        self.result = result or ExecResult(0, cost_usd=0.12, session_id="s-1", summary="feito")

    def run(self, card, pasta, budget_usd):
        self.calls.append((card.id, pasta, budget_usd))
        return self.result


def _setup(tmp_path, **executors):
    ledger = Ledger(tmp_path / "ledger")
    fake = executors or {"claude-code": FakeExecutor()}
    return ledger, Dispatcher(tmp_path, executors=fake, ledger=ledger), fake


# --- ledger ------------------------------------------------------------------------

def test_cartao_ida_e_volta_preserva_campos_e_historico(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    card = ledger.create(titulo="Resumo", objetivo="resumir docs", pronto_quando=["resumo.md existe"])
    assert card.id == "T0001" and card.status == "novo"
    again = parse_card(render_card(ledger.get("T0001")))
    assert again.data["pronto_quando"] == ["resumo.md existe"]
    assert again.history and "criado" in again.history[0]
    assert ledger.create(titulo="Outro", objetivo="x").id == "T0002"


def test_validacao_recusa_campos_errados(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    with pytest.raises(LedgerError, match="executor inválido"):
        ledger.create(titulo="x", objetivo="x", executor="gpt")
    with pytest.raises(LedgerError, match="exige o campo script"):
        ledger.create(titulo="x", objetivo="x", executor="script")
    with pytest.raises(LedgerError, match="id inválido"):
        ledger.get("../etc/passwd")


def test_transicoes_validas_invalidas_e_por_ator(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    card = ledger.create(titulo="x", objetivo="x")
    with pytest.raises(LedgerError, match="transição inválida"):
        ledger.transition(card, "feito")
    with pytest.raises(LedgerError, match="só o despachante"):
        ledger.transition(card, "pronto", actor="cli")
    ledger.transition(card, "aguardando-aprovacao")
    assert ledger.approve(card.id).status == "pronto"
    assert ledger.get(card.id)["aprovado"] is True
    assert ledger.cancel(card.id).status == "cancelado"
    with pytest.raises(LedgerError):
        ledger.cancel(card.id)


def test_escrita_atomica_nao_deixa_temporario(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    card = ledger.create(titulo="x", objetivo="x")
    for _ in range(5):
        ledger.transition(card, "pronto") if card.status == "novo" else ledger.save(card)
    files = sorted(p.name for p in (tmp_path / "ledger" / "cards").iterdir())
    assert files == ["T0001.md"]


def test_trava_exclusiva_e_trava_velha(tmp_path):
    path = tmp_path / "locks" / "T0001.lock"
    first, second = CardLock(path), CardLock(path)
    assert first.acquire() and not second.acquire()
    first.release()
    assert second.acquire()
    second.release()
    stale = CardLock(path, stale_seconds=0)
    path.write_text("{}")
    assert stale.acquire()


def test_criacao_concorrente_gera_ids_distintos(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    ids, errors = [], []

    def worker():
        try:
            ids.append(ledger.create(titulo="x", objetivo="x").id)
        except LedgerError as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and len(set(ids)) == 6


# --- despachante -----------------------------------------------------------------------

def test_fila_vazia_nao_chama_executor(tmp_path):
    _, dispatcher, fake = _setup(tmp_path)
    sleeps = []
    assert dispatcher.step().action == "idle"
    assert dispatcher.run(interval=60, max_cycles=3, sleep=sleeps.append) == 3
    assert fake["claude-code"].calls == [] and sleeps == [60, 60]


def test_executa_registra_custo_sessao_e_log(tmp_path):
    ledger, dispatcher, fake = _setup(tmp_path)
    ledger.create(titulo="x", objetivo="x", teto_usd=0.5)
    result = dispatcher.step()
    assert result.action == "executed"
    card = ledger.get("T0001")
    assert card.status == "feito" and card["custo_usd"] == 0.12 and card["session_id"] == "s-1"
    assert fake["claude-code"].calls[0][2] == 0.5
    run = json.loads((tmp_path / "ledger" / "runs" / "T0001-1.json").read_text())
    assert run["custo_usd"] == 0.12 and run["codigo_saida"] == 0
    assert "env" not in json.dumps(run).lower()


def test_teto_por_execucao_e_teto_esgotado(tmp_path):
    ledger, dispatcher, fake = _setup(tmp_path)
    ledger.create(titulo="grande", objetivo="x", teto_usd=10)
    dispatcher.step()
    assert fake["claude-code"].calls[-1][2] == 2.0  # nunca mais que 2 por execução
    card = ledger.create(titulo="gasto", objetivo="x", teto_usd=0.3)
    card.data["custo_usd"] = 0.3
    ledger.save(card)
    result = dispatcher.step()
    assert result.action == "blocked" and "teto" in result.detail
    assert ledger.get(card.id).status == "falhou"
    assert len(fake["claude-code"].calls) == 1


def test_aprovacao_segura_ate_aprovar(tmp_path):
    ledger, dispatcher, fake = _setup(tmp_path)
    ledger.create(titulo="publicar", objetivo="x", requer_aprovacao=True)
    assert dispatcher.step().action == "held"
    assert ledger.get("T0001").status == "aguardando-aprovacao"
    assert dispatcher.step().action == "idle" and fake["claude-code"].calls == []
    ledger.approve("T0001")
    assert dispatcher.step().action == "executed"


def test_privado_nunca_vai_para_api_de_terceiros(tmp_path):
    script = FakeExecutor("script", third_party=False)
    ledger, dispatcher, fake = _setup(tmp_path, **{"claude-code": FakeExecutor(), "script": script})
    ledger.create(titulo="segredo", objetivo="x", classe_dado="privado")
    result = dispatcher.step()
    assert result.action == "blocked" and "privado" in result.detail
    assert fake["claude-code"].calls == []
    assert "API de terceiros" in ledger.get("T0001")["motivo"]
    ledger.create(titulo="local", objetivo="x", classe_dado="privado", executor="script", script="ls")
    assert dispatcher.step().action == "executed" and script.calls


def test_falha_tenta_de_novo_e_depois_falhou(tmp_path):
    bad = FakeExecutor(result=ExecResult(1, cost_usd=0.01, summary="quebrou", is_error=True))
    ledger, dispatcher, _ = _setup(tmp_path, **{"claude-code": bad})
    ledger.create(titulo="x", objetivo="x", max_tentativas=2)
    assert dispatcher.step().action == "failed"
    assert ledger.get("T0001").status == "pronto"
    dispatcher.step()
    card = ledger.get("T0001")
    assert card.status == "falhou" and card["tentativas"] == 2 and card["custo_usd"] == 0.02


def test_cartao_travado_por_outro_processo_e_pulado(tmp_path):
    ledger, dispatcher, fake = _setup(tmp_path)
    ledger.create(titulo="x", objetivo="x")
    lock = ledger.lock("T0001")
    assert lock.acquire()
    assert dispatcher.step().action == "idle" and fake["claude-code"].calls == []
    lock.release()


def test_executor_indisponivel_e_pasta_inexistente(tmp_path):
    ledger, dispatcher, _ = _setup(tmp_path)
    ledger.create(titulo="x", objetivo="x", executor="codex")
    assert "indisponível" in dispatcher.step().detail
    ledger.create(titulo="y", objetivo="y", pasta="nao/existe")
    assert "pasta não existe" in dispatcher.step().detail


# --- executores reais com processo simulado ----------------------------------------------

def _proc(stdout="", code=0, stderr=""):
    return subprocess.CompletedProcess([], code, stdout=stdout, stderr=stderr)


def test_claude_executor_monta_comando_e_le_json(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "FILA.md").write_text("x")
    card = ledger.create(titulo="x", objetivo="resumir", insumos=[str(fora / "FILA.md")])
    card.data["session_id"] = "antiga"
    seen = {}

    def runner(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return _proc(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                                 "total_cost_usd": 0.031, "session_id": "nova", "result": "ok"}))

    pasta = tmp_path / "work"
    pasta.mkdir()
    result = ClaudeCodeExecutor(runner=runner).run(card, pasta, 0.5)
    cmd = seen["cmd"]
    assert cmd[:2] == ["claude", "-p"] and "--bare" not in cmd
    assert cmd[cmd.index("--max-budget-usd") + 1] == "0.50"
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    assert "Bash" not in cmd[cmd.index("--allowedTools") + 1]
    assert cmd[cmd.index("--resume") + 1] == "antiga"
    assert cmd[cmd.index("--add-dir") + 1] == str(fora.resolve())
    assert seen["cwd"] == pasta
    assert result.ok and result.cost_usd == 0.031 and result.session_id == "nova"
    assert "<prompt do cartão>" in result.command


def test_claude_executor_erro_de_teto(tmp_path):
    card = Ledger(tmp_path / "l").create(titulo="x", objetivo="x")
    out = json.dumps({"subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 0.5})
    result = ClaudeCodeExecutor(runner=lambda cmd, **kw: _proc(out)).run(card, tmp_path, 0.5)
    assert not result.ok and result.cost_usd == 0.5


def test_codex_executor_le_ultima_mensagem(tmp_path):
    card = Ledger(tmp_path / "l").create(titulo="x", objetivo="x", executor="codex")
    lines = "\n".join(json.dumps(e) for e in [
        {"type": "thread.started", "thread_id": "th-1"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "pronto"}}])
    seen = {}

    def runner(cmd, **kw):
        seen["cmd"] = cmd
        return _proc(lines)

    result = CodexExecutor(runner=runner).run(card, tmp_path, 1)
    assert seen["cmd"][:3] == ["codex", "exec", "--json"]
    assert result.ok and result.summary == "pronto" and result.session_id == "th-1"


def test_script_executor_so_roda_lista_permitida(tmp_path):
    allow = tmp_path / "scripts-permitidos.yaml"
    allow.write_text("scripts:\n  listar: {comando: [ls, -1]}\n")
    ledger = Ledger(tmp_path / "l")
    ok_card = ledger.create(titulo="x", objetivo="x", executor="script", script="listar")
    bad_card = ledger.create(titulo="y", objetivo="y", executor="script", script="rm-tudo")
    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        return _proc("a\nb\n")

    ex = ScriptExecutor(allow, runner=runner)
    assert ex.run(ok_card, tmp_path, 0).ok and calls == [["ls", "-1"]]
    bad = ex.run(bad_card, tmp_path, 0)
    assert not bad.ok and "fora da lista" in bad.summary and len(calls) == 1


# --- agenda e importação -------------------------------------------------------------------

def test_agenda_cria_cartao_quando_vence(tmp_path):
    ledger = Ledger(tmp_path / "ledger")
    (tmp_path / "ledger").mkdir()
    (tmp_path / "ledger" / "agenda.yaml").write_text(
        "entradas:\n  - id: resumo-diario\n    cron: '0 7 * * *'\n"
        "    cartao: {titulo: Resumo do dia, objetivo: resumir, executor: claude-code}\n")
    now = [datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)]
    agenda = Agenda(ledger, clock=lambda: now[0])
    assert agenda.tick() == []  # primeira vez só marca
    now[0] += timedelta(minutes=30)
    assert agenda.tick() == []
    now[0] += timedelta(hours=1)
    created = agenda.tick()
    assert [c["titulo"] for c in created] == ["Resumo do dia"]
    assert created[0]["origem"].startswith("agenda:resumo-diario:")
    assert agenda.tick() == []


def test_import_fila_cria_novos_com_aprovacao_sem_alterar_origem(tmp_path):
    fila = tmp_path / "FILA.md"
    text = "# Fila\n- [x] feita\n- [ ] Tarefa A: fazer algo\n- [~] andando\n- [ ] Tarefa B\n"
    fila.write_text(text)
    ledger = Ledger(tmp_path / "ledger")
    created = import_fila(ledger, fila)
    assert [c["titulo"] for c in created] == ["Tarefa A", "Tarefa B"]
    assert all(c["requer_aprovacao"] and c.status == "novo" for c in created)
    assert import_fila(ledger, fila) == []
    assert fila.read_text() == text


def test_cli_tasks_e_dispatch(tmp_path, monkeypatch, capsys):
    project = str(tmp_path)
    assert cli.main(["--project", project, "tasks", "new", "Resumo", "--teto", "0.5",
                     "--pronto", "resumo.md existe", "--requer-aprovacao"]) == 0
    assert cli.main(["--project", project, "tasks", "list"]) == 0
    assert "T0001" in capsys.readouterr().out
    fake = FakeExecutor()
    monkeypatch.setattr(cli, "Dispatcher",
                        lambda p: Dispatcher(p, executors={"claude-code": fake}))
    assert cli.main(["--project", project, "dispatch", "once"]) == 0
    assert "held" in capsys.readouterr().out
    assert cli.main(["--project", project, "tasks", "approve", "T0001"]) == 0
    assert cli.main(["--project", project, "dispatch", "run", "--max-ciclos", "2",
                     "--intervalo", "0"]) == 0
    assert Ledger.for_project(Path(project)).get("T0001").status == "feito"
    assert len(fake.calls) == 1


def test_insumo_relativo_parte_da_raiz_do_projeto(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "work").mkdir()
    seen = []

    class Spy(FakeExecutor):
        def run(self, card, pasta, budget_usd):
            seen.append(list(card["insumos"]))
            return super().run(card, pasta, budget_usd)

    ledger, dispatcher, _ = _setup(tmp_path, **{"claude-code": Spy()})
    ledger.create(titulo="x", objetivo="x", insumos=["docs"], pasta="work")
    assert dispatcher.step().action == "executed"
    assert seen == [[str((tmp_path / "docs").resolve())]]
    assert ledger.get("T0001")["insumos"] == ["docs"]
