"""CLI do harness: validate | plan | apply | destroy | status | drift."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import engine, graph
from .benchmark import BenchmarkError, BenchmarkStore, read_suite, suite_dir, validate_suite
from .dispatcher import Dispatcher, import_fila
from .doctor import merged_env, run_doctor
from .keys import DEFAULT_CLIENTS, GatewayKeys, KeysError, default_keys_dir, format_row, save_key
from .ledger import Ledger, LedgerError
from .spec import SpecError, load_spec

TEMPLATES = Path(__file__).parent / "templates"

GLYPH = {"create": "+", "update": "~", "delete": "-", "noop": "="}


def _spec_path(project: str) -> Path:
    return Path(project) / "components.yaml"


def _print_plan(p: engine.Plan) -> None:
    for c in p.changes:
        line = f"  {GLYPH[c.action]} {c.rid} ({c.kind})"
        extra = " ".join(x for x in (c.reason, f"[{c.health}]" if c.health else "") if x)
        print(line + (f"   {extra}" if extra else ""))
    print("\n" + p.summary())


def _plan_dict(p: engine.Plan) -> dict:
    return {
        "changes": [
            {"action": c.action, "rid": c.rid, "kind": c.kind,
             "reason": c.reason, "health": c.health}
            for c in p.changes
        ],
        "has_changes": p.has_changes,
        "summary": p.summary(),
    }


def _emit_json(payload) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def cmd_validate(a) -> int:
    spec = load_spec(_spec_path(a.project))
    issues = graph.validate(spec)
    if issues:
        print("INVÁLIDO:")
        for i in issues:
            print("  - " + i)
        return 1
    print(f"OK — {len(spec.enabled())} componentes habilitados, grafo consistente.")
    return 0


def cmd_plan(a) -> int:
    spec = load_spec(_spec_path(a.project))
    env = merged_env(Path(a.project), dict(os.environ), spec)
    p = engine.plan(spec, a.project, env=env, target=a.target)
    disabled = [c for c in spec.components if not c.enabled]
    if a.json:
        _emit_json({**_plan_dict(p),
                    "disabled": [{"id": c.id, "kind": c.type} for c in disabled]})
    else:
        _print_plan(p)
        if disabled:
            print(f"\nDesligados ({len(disabled)}, ligue com enabled: true no components.yaml):")
            for c in disabled:
                print(f"  . {c.id} ({c.type})")
    return 0


def cmd_apply(a) -> int:
    spec = load_spec(_spec_path(a.project))
    env = merged_env(Path(a.project), dict(os.environ), spec)
    if any(c.type == "service" and c.module.get("manage") for c in spec.enabled()):
        failed = [check for check in run_doctor(spec, a.project, env) if check.status == "fail"]
        if failed:
            print("Preflight falhou:", file=sys.stderr)
            for check in failed:
                print(f"  - {check.name}: {check.detail}", file=sys.stderr)
            print("Rode 'harness --project <pasta> doctor' para o diagnóstico completo.",
                  file=sys.stderr)
            return 2
    p = engine.plan(spec, a.project, env=env, target=a.target)
    _print_plan(p)
    if not p.has_changes:
        print("Nada a aplicar.")
        return 0
    if not a.auto_approve:
        if input("\nAplicar? [y/N] ").strip().lower() != "y":
            print("Cancelado.")
            return 1
    engine.apply(spec, a.project, env=env, target=a.target)
    print("Aplicado.")
    return 0


def cmd_destroy(a) -> int:
    spec = load_spec(_spec_path(a.project))
    comp = spec.by_id(a.id)
    if comp is None:
        print(f"componente '{a.id}' não existe no spec.")
        return 1
    comp.enabled = False
    p = engine.apply(spec, a.project)
    _print_plan(p)
    print(f"'{a.id}' desativado e removido.")
    return 0


def cmd_init(a) -> int:
    src = TEMPLATES / a.template
    if not src.exists():
        print(f"template '{a.template}' não existe em {TEMPLATES}")
        return 1
    dest = Path(a.project)
    if (dest / "components.yaml").exists():
        print(f"já existe components.yaml em {dest} — abortando.")
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.rglob("*"):
        rel = item.relative_to(src)
        target = dest / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
    print(f"projeto criado em {dest}. Rode: harness --project {dest} apply --auto-approve")
    return 0


def cmd_status(a) -> int:
    spec = load_spec(_spec_path(a.project))
    env = merged_env(Path(a.project), dict(os.environ), spec)
    res = engine.status(a.project, spec, env)
    if a.json:
        _emit_json(res)
        return 0
    if not res:
        print("sem state (rode apply).")
        return 0
    for rid, e in res.items():
        print(f"  {rid:28} {e.get('health','?'):16} {e.get('last_applied','')}")
    return 0


def cmd_drift(a) -> int:
    spec = load_spec(_spec_path(a.project))
    env = merged_env(Path(a.project), dict(os.environ), spec)
    p = engine.plan(spec, a.project, env=env)
    drift = [c for c in p.changes if c.action != "noop"]
    if a.json:
        _emit_json(_plan_dict(engine.Plan(drift)))
        return 1 if drift else 0
    if not drift:
        print("Sem drift.")
        return 0
    print("Drift detectado:")
    _print_plan(engine.Plan(drift))
    return 1


def cmd_doctor(a) -> int:
    spec = load_spec(_spec_path(a.project))
    checks = run_doctor(spec, a.project, dict(os.environ))
    glyph = {"ok": "OK", "warn": "WARN", "fail": "FAIL"}
    for check in checks:
        print(f"  [{glyph[check.status]:4}] {check.name:24} {check.detail}")
    return 1 if any(c.status == "fail" for c in checks) else 0


def cmd_keys(a) -> int:
    """Chaves virtuais por cliente no gateway; o valor da chave nunca vai para log/state."""
    project = Path(a.project)
    spec = load_spec(_spec_path(a.project))
    try:
        gw = GatewayKeys(merged_env(project, dict(os.environ), spec))
        if a.keys_cmd == "list":
            keys = gw.list()
            if a.json:
                _emit_json(keys)
            elif not keys:
                print("Nenhuma chave. Crie com: harness keys create " + " ".join(DEFAULT_CLIENTS))
            else:
                for info in keys:
                    print("  " + format_row(info))
            return 0
        if a.keys_cmd == "info":
            info = gw.find(a.name)
            if info is None:
                print(f"chave '{a.name}' não encontrada", file=sys.stderr)
                return 1
            if a.json:
                _emit_json(info)
            else:
                print("  " + format_row(info))
            return 0
        names = a.names or list(DEFAULT_CLIENTS)
        out_dir = Path(a.dir) if a.dir else default_keys_dir()
        for name in names:
            key = gw.create(name)
            if a.show:
                print(f"{name}: {key}")
                print("  (mostrada só agora; guarde no cliente)")
            else:
                path = save_key(name, key, out_dir)
                print(f"{name}: chave criada, teto US$ {gw.budget:g} por {gw.duration}, gravada em {path}")
        return 0
    except KeysError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2


def _card_row(card) -> str:
    custo = f"US$ {float(card['custo_usd'] or 0):.4f}/{float(card['teto_usd'] or 0):.2f}"
    return f"  {card.id:<7} {card.status:<21} {card['executor']:<12} {custo:<18} {card['titulo']}"


def cmd_tasks(a) -> int:
    ledger = Ledger.for_project(a.project)
    try:
        if a.tasks_cmd == "new":
            card = ledger.create(
                titulo=a.titulo, objetivo=a.objetivo or a.titulo, pronto_quando=a.pronto or [],
                insumos=a.insumo or [], executor=a.executor, pasta=a.pasta, script=a.script,
                classe_dado=a.classe, teto_usd=a.teto, requer_aprovacao=a.requer_aprovacao)
            print(f"{card.id} criado ({card.status})")
        elif a.tasks_cmd == "list":
            cards = ledger.list(a.status)
            if a.json:
                _emit_json([c.data for c in cards])
            elif not cards:
                print("Quadro vazio.")
            else:
                for card in cards:
                    print(_card_row(card))
        elif a.tasks_cmd == "show":
            card = ledger.get(a.id)
            if a.json:
                _emit_json({**card.data, "historico": card.history})
            else:
                for key, value in card.data.items():
                    print(f"  {key}: {value}")
                print("  histórico:")
                for line in card.history:
                    print(f"    - {line}")
        elif a.tasks_cmd == "approve":
            print(f"{a.id}: {ledger.approve(a.id).status}")
        elif a.tasks_cmd == "cancel":
            print(f"{a.id}: {ledger.cancel(a.id).status}")
        elif a.tasks_cmd == "import-fila":
            created = import_fila(ledger, a.caminho, executor=a.executor, pasta=a.pasta,
                                  teto_usd=a.teto)
            for card in created:
                print(_card_row(card))
            print(f"{len(created)} cartões criados (o arquivo de origem não foi alterado).")
        return 0
    except (LedgerError, OSError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2


def cmd_dispatch(a) -> int:
    dispatcher = Dispatcher(a.project)

    def show(result) -> None:
        if result.action != "idle" or a.verbose:
            stamp = time.strftime("%H:%M:%S")
            print(f"[{stamp}] {result.action} {result.card_id or ''} {result.detail}".rstrip(),
                  flush=True)

    if a.dispatch_cmd == "once":
        result = dispatcher.step()
        show(result)
        if result.action == "idle":
            print("Nenhum cartão para executar.")
        return 0
    try:
        dispatcher.run(interval=a.intervalo, max_cycles=a.max_ciclos, on_step=show)
    except KeyboardInterrupt:
        print("despachante parado.")
    return 0


def cmd_ui(a) -> int:
    from .ui import run_ui
    try:
        run_ui(a.project, a.port, not a.no_browser)
    except RuntimeError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_benchmark(a) -> int:
    root = Path(a.project).resolve()
    store = BenchmarkStore(root)
    if a.benchmark_cmd == "list":
        _emit_json({"suites": [path.stem for path in suite_dir(root).glob("*.yaml")], "comparisons": store.list("comparisons")})
        return 0
    if a.benchmark_cmd == "validate":
        _emit_json(validate_suite(read_suite(root, a.suite)))
        return 0
    if a.benchmark_cmd == "report":
        run = store.run(a.run_id)
        if a.format == "json": _emit_json(run)
        else: print(json.dumps(run.get("summary", []), ensure_ascii=False))
        return 0
    if a.benchmark_cmd == "cancel":
        run = store.run(a.run_id); run["cancelled"] = True; store.update_run(a.run_id, "running", run); print("Cancelamento solicitado."); return 0
    print("Use o painel para iniciar execuções: harness --project . ui")
    return 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="harness", description="harness-iac (plan/apply)")
    ap.add_argument("--project", default=".", help="pasta com components.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ap_init = sub.add_parser("init")
    ap_init.add_argument("--template", default="starter")
    ap_init.set_defaults(fn=cmd_init)
    sub.add_parser("validate").set_defaults(fn=cmd_validate)
    ap_plan = sub.add_parser("plan")
    ap_plan.add_argument("--json", action="store_true", help="saída estruturada")
    ap_plan.add_argument("--target", help="restringe ao componente e suas dependências")
    ap_plan.set_defaults(fn=cmd_plan)
    ap_apply = sub.add_parser("apply")
    ap_apply.add_argument("--auto-approve", action="store_true")
    ap_apply.add_argument("--target", help="aplica só o componente e suas dependências")
    ap_apply.set_defaults(fn=cmd_apply)
    ap_d = sub.add_parser("destroy")
    ap_d.add_argument("id")
    ap_d.set_defaults(fn=cmd_destroy)
    ap_status = sub.add_parser("status")
    ap_status.add_argument("--json", action="store_true", help="saída estruturada")
    ap_status.set_defaults(fn=cmd_status)
    ap_drift = sub.add_parser("drift")
    ap_drift.add_argument("--json", action="store_true", help="saída estruturada")
    ap_drift.set_defaults(fn=cmd_drift)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    for name in ("ui", "painel"):  # 'painel' é apelido de 'ui'
        ap_ui = sub.add_parser(name, help="abre o painel web local em 127.0.0.1")
        ap_ui.add_argument("--port", type=int, default=8765)
        ap_ui.add_argument("--no-browser", action="store_true")
        ap_ui.set_defaults(fn=cmd_ui)
    ap_keys = sub.add_parser("keys", help="chaves virtuais do gateway, uma por cliente, com teto")
    ksub = ap_keys.add_subparsers(dest="keys_cmd", required=True)
    klist = ksub.add_parser("list")
    klist.add_argument("--json", action="store_true")
    kinfo = ksub.add_parser("info")
    kinfo.add_argument("name")
    kinfo.add_argument("--json", action="store_true")
    kcreate = ksub.add_parser("create", help="sem nome: cria " + ", ".join(DEFAULT_CLIENTS))
    kcreate.add_argument("names", nargs="*")
    kcreate.add_argument("--dir", help="pasta do arquivo da chave (padrão ~/.config/harnos/keys)")
    kcreate.add_argument("--show", action="store_true", help="mostra a chave uma vez em vez de gravar")
    ap_keys.set_defaults(fn=cmd_keys)
    ap_tasks = sub.add_parser("tasks", help="quadro de tarefas (ledger/)")
    tsub = ap_tasks.add_subparsers(dest="tasks_cmd", required=True)
    tnew = tsub.add_parser("new")
    tnew.add_argument("titulo")
    tnew.add_argument("--objetivo")
    tnew.add_argument("--pronto", action="append", help="critério de pronto (repetível)")
    tnew.add_argument("--insumo", action="append", help="caminho de insumo (repetível)")
    tnew.add_argument("--executor", choices=("claude-code", "codex", "script"), default="claude-code")
    tnew.add_argument("--pasta", default=".")
    tnew.add_argument("--script", help="nome em ledger/scripts-permitidos.yaml")
    tnew.add_argument("--classe", choices=("publico", "privado"), default="publico")
    tnew.add_argument("--teto", type=float, default=0.5, help="teto do cartão em US$")
    tnew.add_argument("--requer-aprovacao", action="store_true")
    tlist = tsub.add_parser("list")
    tlist.add_argument("--status")
    tlist.add_argument("--json", action="store_true")
    tshow = tsub.add_parser("show")
    tshow.add_argument("id")
    tshow.add_argument("--json", action="store_true")
    tsub.add_parser("approve").add_argument("id")
    tsub.add_parser("cancel").add_argument("id")
    timport = tsub.add_parser("import-fila", help="linhas '- [ ]' viram cartões novos")
    timport.add_argument("caminho")
    timport.add_argument("--executor", choices=("claude-code", "codex", "script"), default="claude-code")
    timport.add_argument("--pasta", default=".")
    timport.add_argument("--teto", type=float, default=0.5)
    ap_tasks.set_defaults(fn=cmd_tasks)
    ap_dispatch = sub.add_parser("dispatch", help="despachante do quadro (sem modelo)")
    dsub = ap_dispatch.add_subparsers(dest="dispatch_cmd", required=True)
    dsub.add_parser("once")
    drun = dsub.add_parser("run")
    drun.add_argument("--intervalo", type=float, default=60)
    drun.add_argument("--max-ciclos", type=int)
    ap_dispatch.add_argument("--verbose", action="store_true")
    ap_dispatch.set_defaults(fn=cmd_dispatch)
    ap_benchmark = sub.add_parser("benchmark", help="validar e consultar benchmarks locais")
    bsub = ap_benchmark.add_subparsers(dest="benchmark_cmd", required=True)
    bsub.add_parser("list")
    bvalidate = bsub.add_parser("validate"); bvalidate.add_argument("suite")
    breport = bsub.add_parser("report"); breport.add_argument("run_id"); breport.add_argument("--format", choices=("json", "csv", "html"), default="json")
    bcancel = bsub.add_parser("cancel"); bcancel.add_argument("run_id")
    ap_benchmark.set_defaults(fn=cmd_benchmark)

    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (SpecError, graph.GraphError, BenchmarkError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
