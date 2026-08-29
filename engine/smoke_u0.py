#!/usr/bin/env python3
"""Smoke-test ao vivo da camada de capacidade (Fase U0).

Sobe o app FastAPI EM PROCESSO (via TestClient, como o tests/test_ui.py) e
exercita os 4 grupos de endpoint de capacidade contra o demo-project real:

    GET  /api/v1/capabilities
    POST /api/v1/projects/{id}/capabilities/plan     (preview, sem mutação)
    GET  /api/v1/projects/{id}/capabilities/{cap}/readiness
    GET/POST /api/v1/projects/{id}/onboarding        (checkpoint round-trip)

Testa as ROTAS do app.py + o ControlPlane juntos. Não precisa de Docker nem de
rede: o `plan` é um preview, o `readiness` apenas reporta o estado atual (sem o
stack no ar os componentes aparecem 'blocked'/'unknown' — isso é esperado e
mesmo assim valida o endpoint).

Como rodar (na pasta engine):
    python smoke_u0.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path


def find_engine(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "harness" / "ui" / "app.py").is_file():
            return candidate
    raise SystemExit("ERRO: não achei a raiz do engine (harness/ui/app.py). "
                     "Rode este script de dentro da pasta engine.")


ENGINE = find_engine(Path(__file__).resolve().parent)
sys.path.insert(0, str(ENGINE))

from fastapi.testclient import TestClient  # noqa: E402

from harness.ui.app import create_app  # noqa: E402
from harness.ui.service import ControlPlane, ProjectRegistry  # noqa: E402

TOKEN = "u0-smoke-token"
ORIGIN = {"Origin": "http://127.0.0.1:8765"}
DEMO = ENGINE / "examples" / "demo-project"


def main() -> int:
    if not (DEMO / "components.yaml").is_file():
        raise SystemExit(f"ERRO: demo-project não encontrado em {DEMO}")

    registry = ProjectRegistry(Path(tempfile.mkdtemp()) / "registry.json")
    client = TestClient(create_app(ControlPlane(registry), session_token=TOKEN))
    assert client.post(f"/api/v1/session/bootstrap?token={TOKEN}").status_code == 200, "bootstrap falhou"
    created = client.post("/api/v1/projects", json={"path": str(DEMO)}, headers=ORIGIN)
    assert created.status_code == 200, f"registro do projeto: {created.text}"
    pid = created.json()["id"]

    report: list[str] = []

    # [1] GET /capabilities ---------------------------------------------------
    caps = client.get("/api/v1/capabilities")
    assert caps.status_code == 200, f"/capabilities: {caps.text}"
    body = caps.json()
    catalog, profiles = body.get("capabilities", []), body.get("profiles", [])
    assert catalog, "catálogo de capacidades vazio"
    assert profiles, "perfis de provedor vazios"
    report.append(f"[1] /capabilities: {len(catalog)} capacidades, "
                  f"{len(profiles)} perfis ({', '.join(p.get('id', '?') for p in profiles)})")

    # [2] POST capabilities/plan ---------------------------------------------
    cap_ids = [c["id"] for c in catalog if c.get("id")]
    before = (DEMO / "components.yaml").read_text(encoding="utf-8")
    plannable: list[tuple[str, dict]] = []
    blocked_by_missing: list[str] = []
    for cid in cap_ids:
        resp = client.post(f"/api/v1/projects/{pid}/capabilities/plan",
                           json={"capabilities": [cid], "profile": "managed"}, headers=ORIGIN)
        if resp.status_code == 200:
            plannable.append((cid, resp.json()))
        else:
            blocked_by_missing.append(cid)
    after = (DEMO / "components.yaml").read_text(encoding="utf-8")
    assert before == after, "FALHA CRÍTICA: o plan mutou o components.yaml (deveria ser preview puro)"
    assert plannable, ("nenhuma capacidade plannável no demo-project — inesperado "
                       f"(bloqueadas por componentes ausentes: {blocked_by_missing})")
    chosen, plan_body = plannable[0]
    assert plan_body.get("components"), f"plan de '{chosen}' sem componentes"
    plan_id = plan_body.get("planId", "—")
    report.append(f"[2] plan '{chosen}': {len(plan_body['components'])} componentes "
                  f"({', '.join(plan_body['components'])}), planId={plan_id}, components.yaml intacto")
    report.append(f"    · plannáveis no demo-project: {[c for c, _ in plannable]}")
    report.append(f"    · exigem componente ausente: {blocked_by_missing}")

    # [3] GET readiness -------------------------------------------------------
    rd = client.get(f"/api/v1/projects/{pid}/capabilities/{chosen}/readiness")
    assert rd.status_code == 200, f"readiness: {rd.text}"
    rbody = rd.json()
    assert rbody.get("status") in {"ready", "blocked"}, f"status de readiness inesperado: {rbody}"
    report.append(f"[3] readiness '{chosen}': status={rbody['status']} "
                  f"degraded={rbody.get('degraded')} blockers={rbody.get('blockers')}")

    # [4] onboarding get/save/get --------------------------------------------
    assert client.get(f"/api/v1/projects/{pid}/onboarding").status_code == 200, "onboarding GET inicial falhou"
    checkpoint = {"stage": "essenciais", "completedSteps": ["objetivo"], "pendingAction": "credencial"}
    saved = client.post(f"/api/v1/projects/{pid}/onboarding", json=checkpoint, headers=ORIGIN)
    assert saved.status_code == 200 and saved.json().get("ok"), f"onboarding POST: {saved.text}"
    reread = client.get(f"/api/v1/projects/{pid}/onboarding").json()
    assert reread.get("stage") == "essenciais" and "objetivo" in (reread.get("completedSteps") or []), \
        f"checkpoint não persistiu: {reread}"
    report.append(f"[4] onboarding: salvou e releu (stage={reread.get('stage')}, "
                  f"steps={reread.get('completedSteps')}, pending={reread.get('pendingAction')})")

    print("\n".join(report))
    print("\nSMOKE-TEST U0: OK — 4/4 grupos de endpoint verdes")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"\nSMOKE-TEST U0: FALHOU -> {exc}")
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"\nSMOKE-TEST U0: ERRO -> {exc}")
        sys.exit(2)
