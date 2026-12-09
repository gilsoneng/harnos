"""FastAPI local do painel HarnOS."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import webbrowser
from pathlib import Path
from typing import Any

from .operate import Operate, OperateError
from .service import ControlPlane, RevisionConflict, UiError


def _static_dir() -> Path:
    return Path(__file__).parent / "static"


def create_app(control: ControlPlane | None = None, session_token: str | None = None,
               operate: Operate | None = None):
    try:
        from fastapi import FastAPI, HTTPException, Request, Response
        from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
    except ImportError as exc:  # pragma: no cover - depende do extra ui
        raise RuntimeError('Instale a interface: pip install -e ".[ui]"') from exc

    # Com ``from __future__ import annotations``, FastAPI resolve estas anotações
    # pelo namespace do módulo; as classes são importadas sob demanda para manter a
    # CLI utilizável sem o extra ``ui``.
    globals().update({"Request": Request, "Response": Response})

    control = control or ControlPlane()
    session_secret = session_token or secrets.token_urlsafe(32)
    app = FastAPI(title="HarnOS UI", docs_url=None, redoc_url=None)
    app.state.control = control
    app.state.session_token = session_secret
    ops = operate or Operate(control)
    app.state.operate = ops

    @app.on_event("shutdown")
    async def stop_children():
        ops.process.stop_all()  # o despachante filho não sobrevive ao painel

    @app.exception_handler(OperateError)
    async def operate_error(_: Request, exc: OperateError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(UiError)
    async def ui_error(_: Request, exc: UiError):
        return JSONResponse({"detail": str(exc)}, status_code=409 if isinstance(exc, RevisionConflict) else 400)

    @app.middleware("http")
    async def local_session(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.url.path != "/api/v1/session/bootstrap":
            if request.cookies.get("harness_session") != session_secret:
                return JSONResponse({"detail": "Sessão local inválida"}, status_code=401)
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                origin = request.headers.get("origin", "")
                expected = f"http://127.0.0.1:{request.url.port or 8765}"
                if origin != expected:
                    return JSONResponse({"detail": "Origem não autorizada"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
        return response

    @app.post("/api/v1/session/bootstrap")
    async def bootstrap(request: Request, response: Response, token: str = ""):
        if not secrets.compare_digest(token, session_secret):
            raise HTTPException(status_code=401, detail="Token de inicialização inválido")
        response.set_cookie("harness_session", session_secret, httponly=True, samesite="strict", secure=False,
                            max_age=8 * 60 * 60)
        return {"ok": True}

    @app.get("/api/v1/projects")
    async def projects():
        return control.registry.list()

    @app.post("/api/v1/projects")
    async def add_project(payload: dict[str, Any]):
        return control.register_project(str(payload.get("path", "")))

    @app.post("/api/v1/projects/{project_id}/activate")
    async def activate(project_id: str):
        return control.registry.activate(project_id)

    @app.get("/api/v1/projects/{project_id}/snapshot")
    async def snapshot(project_id: str):
        return control.snapshot(project_id)

    @app.post("/api/v1/projects/{project_id}/doctor")
    async def doctor(project_id: str):
        return {"checks": control.doctor(project_id)}

    @app.post("/api/v1/projects/{project_id}/validate")
    async def validate(project_id: str):
        return control.validate(project_id)

    @app.post("/api/v1/projects/{project_id}/plan")
    async def plan(project_id: str, payload: dict[str, Any] | None = None):
        payload = payload or {}
        intent = str(payload.get("intent", ""))
        if intent:
            return control.create_intent_plan(project_id, intent, str(payload.get("target", "")))
        return control.create_plan(project_id)

    @app.post("/api/v1/projects/{project_id}/apply")
    async def apply(project_id: str, payload: dict[str, Any], response: Response):
        response.status_code = 202
        return control.apply(project_id, str(payload.get("planId", "")))

    # -- Capacidade (Fase U0 do redesenho) -------------------------------- #
    @app.get("/api/v1/capabilities")
    async def capabilities():
        return control.capabilities()

    @app.post("/api/v1/projects/{project_id}/capabilities/plan")
    async def capability_plan(project_id: str, payload: dict[str, Any]):
        caps = payload.get("capabilities", [])
        if not isinstance(caps, list) or not caps:
            raise UiError("Informe ao menos uma capacidade")
        return control.capability_plan(project_id, [str(c) for c in caps],
                                       str(payload.get("profile", "managed")))

    @app.get("/api/v1/projects/{project_id}/capabilities/{capability_id}/readiness")
    async def capability_readiness(project_id: str, capability_id: str):
        return control.capability_readiness(project_id, capability_id)

    @app.get("/api/v1/projects/{project_id}/onboarding")
    async def onboarding_get(project_id: str):
        return control.onboarding_get(project_id)

    @app.post("/api/v1/projects/{project_id}/onboarding")
    async def onboarding_save(project_id: str, payload: dict[str, Any]):
        return control.onboarding_save(project_id, payload)

    @app.post("/api/v1/projects/{project_id}/components/{component_id}/{action}")
    async def operate(project_id: str, component_id: str, action: str, response: Response):
        if action not in {"start", "stop", "restart"}:
            raise HTTPException(status_code=404, detail="Ação não suportada")
        response.status_code = 202
        return control.operate(project_id, component_id, action)

    @app.get("/api/v1/projects/{project_id}/components/{component_id}/logs")
    async def logs(project_id: str, component_id: str, tail: int = 200):
        return control.logs(project_id, component_id, tail)

    @app.get("/api/v1/projects/{project_id}/documents/{name}")
    async def document(project_id: str, name: str):
        return control.document(project_id, name)

    @app.put("/api/v1/projects/{project_id}/documents/{name}")
    async def save_document(project_id: str, name: str, payload: dict[str, Any]):
        return control.save_document(project_id, name, str(payload.get("content", "")), str(payload.get("revision", "")))

    @app.post("/api/v1/projects/{project_id}/components/{component_id}/enabled")
    async def toggle_component(project_id: str, component_id: str, payload: dict[str, Any]):
        return control.toggle_component(project_id, component_id, bool(payload.get("enabled")), str(payload.get("revision", "")))

    @app.get("/api/v1/projects/{project_id}/settings")
    async def settings(project_id: str):
        return control.settings(project_id)

    @app.patch("/api/v1/projects/{project_id}/settings")
    async def save_settings(project_id: str, payload: dict[str, Any]):
        changes = payload.get("changes", {})
        if not isinstance(changes, dict):
            raise UiError("Alterações inválidas")
        return control.save_settings(project_id, {str(key): str(value) for key, value in changes.items()})

    @app.post("/api/v1/secrets/generate")
    async def generate_secret(payload: dict[str, Any]):
        return {"value": control.generate_secret(str(payload.get("kind", "token")))}

    @app.post("/api/v1/projects/{project_id}/memory/index")
    async def memory_index(project_id: str, payload: dict[str, Any], response: Response):
        response.status_code = 202
        return control.index_memory(project_id, str(payload.get("root", ".")), bool(payload.get("force", False)))

    @app.post("/api/v1/projects/{project_id}/memory/recall")
    async def recall(project_id: str, payload: dict[str, Any]):
        return control.recall(project_id, str(payload.get("query", "")), str(payload.get("kind", "auto")), int(payload.get("k", 5)))

    @app.get("/api/v1/projects/{project_id}/observability/summary")
    async def observability(project_id: str):
        return control.observability(project_id)

    @app.get("/api/v1/projects/{project_id}/observability/status")
    async def observability_status(project_id: str):
        return control.observability(project_id)

    @app.post("/api/v1/projects/{project_id}/observability/probe")
    async def observability_probe(project_id: str):
        return control.observability_probe(project_id)

    @app.get("/api/v1/projects/{project_id}/topologies")
    async def topologies(project_id: str):
        return {"topologies": control.topology_list(project_id)}

    @app.post("/api/v1/projects/{project_id}/topologies")
    async def create_topology(project_id: str, payload: dict[str, Any]):
        topology_id = str(payload.get("id") or payload.get("name") or "topologia")
        return control.save_topology(project_id, topology_id, payload)

    @app.get("/api/v1/projects/{project_id}/topologies/{topology_id}")
    async def topology(project_id: str, topology_id: str):
        return control.topology_get(project_id, topology_id)

    @app.put("/api/v1/projects/{project_id}/topologies/{topology_id}")
    async def update_topology(project_id: str, topology_id: str, payload: dict[str, Any]):
        return control.save_topology(project_id, topology_id, payload, str(payload.get("revision", "")))

    @app.post("/api/v1/projects/{project_id}/topologies/{topology_id}/validate")
    async def validate_topology(project_id: str, topology_id: str):
        return control.validate_topology(project_id, topology_id)

    @app.post("/api/v1/projects/{project_id}/topologies/{topology_id}/plan")
    async def plan_topology(project_id: str, topology_id: str):
        return control.plan_topology(project_id, topology_id)

    @app.post("/api/v1/projects/{project_id}/topologies/{topology_id}/archive")
    async def archive_topology(project_id: str, topology_id: str, payload: dict[str, Any] | None = None):
        return control.archive_topology(project_id, topology_id, (payload or {}).get("revision", ""))

    @app.get("/api/v1/projects/{project_id}/routers")
    async def routers(project_id: str):
        return control.routers(project_id)

    @app.post("/api/v1/projects/{project_id}/routers/{router_name}/dry-run")
    async def router_dry_run(project_id: str, router_name: str, payload: dict[str, Any] | None = None):
        return control.router_dry_run(project_id, router_name, payload or {})

    @app.get("/api/v1/projects/{project_id}/benchmark/suites")
    async def benchmark_suites(project_id: str): return {"suites": control.benchmark_suites(project_id)}

    @app.get("/api/v1/projects/{project_id}/benchmark/suites/{name}")
    async def benchmark_suite(project_id: str, name: str): return control.benchmark_suite(project_id, name)

    @app.put("/api/v1/projects/{project_id}/benchmark/suites/{name}")
    async def save_benchmark_suite(project_id: str, name: str, payload: dict[str, Any]):
        return control.save_benchmark_suite(project_id, name, str(payload.get("content", "")), str(payload.get("revision", "")))

    @app.get("/api/v1/projects/{project_id}/benchmark/models")
    async def benchmark_models(project_id: str): return {"models": control.benchmark_models(project_id)}

    @app.post("/api/v1/projects/{project_id}/benchmark/models")
    async def save_benchmark_model(project_id: str, payload: dict[str, Any]): return control.save_benchmark_model(project_id, payload)

    @app.get("/api/v1/projects/{project_id}/benchmark/profiles")
    async def benchmark_profiles(project_id: str): return {"profiles": control.benchmark_profiles(project_id)}

    @app.post("/api/v1/projects/{project_id}/benchmark/profiles")
    async def save_benchmark_profile(project_id: str, payload: dict[str, Any]): return control.save_benchmark_profile(project_id, payload)

    @app.get("/api/v1/projects/{project_id}/benchmark/comparisons")
    async def benchmark_comparisons(project_id: str): return {"comparisons": control.benchmark_comparisons(project_id)}

    @app.post("/api/v1/projects/{project_id}/benchmark/comparisons")
    async def save_benchmark_comparison(project_id: str, payload: dict[str, Any]): return control.save_benchmark_comparison(project_id, payload)

    @app.post("/api/v1/projects/{project_id}/benchmark/comparisons/{comparison_id}/clone")
    async def clone_benchmark_comparison(project_id: str, comparison_id: str): return control.clone_benchmark_comparison(project_id, comparison_id)

    @app.post("/api/v1/projects/{project_id}/benchmark/comparisons/{comparison_id}/estimate")
    async def benchmark_estimate(project_id: str, comparison_id: str): return control.benchmark_estimate(project_id, comparison_id)

    @app.post("/api/v1/projects/{project_id}/benchmark/comparisons/{comparison_id}/runs")
    async def run_benchmark(project_id: str, comparison_id: str, payload: dict[str, Any], response: Response):
        response.status_code = 202; return control.run_benchmark(project_id, comparison_id, bool(payload.get("confirmPhysical", False)))

    @app.get("/api/v1/projects/{project_id}/benchmark/runs/{run_id}")
    async def benchmark_run(project_id: str, run_id: str): return control.benchmark_run(project_id, run_id)

    @app.post("/api/v1/projects/{project_id}/benchmark/runs/{run_id}/cancel")
    async def cancel_benchmark(project_id: str, run_id: str): return control.cancel_benchmark(project_id, run_id)

    @app.get("/api/v1/projects/{project_id}/benchmark/runs/{run_id}/report")
    async def benchmark_report(project_id: str, run_id: str, format: str = "json"): return control.benchmark_report(project_id, run_id, format)

    @app.get("/api/v1/templates")
    async def templates():
        return {"templates": control.template_catalog()}

    @app.post("/api/v1/projects/{project_id}/templates/{template_id}/preview")
    async def preview_template(project_id: str, template_id: str, payload: dict[str, Any]):
        return control.preview_template(project_id, template_id, str(payload.get("path", "")))

    @app.post("/api/v1/projects/{project_id}/templates/{template_id}/create")
    async def create_template(project_id: str, template_id: str, payload: dict[str, Any]):
        return control.create_template(project_id, template_id, str(payload.get("path", "")))

    @app.get("/api/v1/jobs/{job_id}")
    async def job(job_id: str):
        return control.jobs.get(job_id)

    @app.get("/api/v1/jobs/{job_id}/events")
    async def events(job_id: str):
        async def stream():
            cursor = 0
            while True:
                current = control.jobs.get(job_id)
                for event in current["events"][cursor:]:
                    yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
                cursor = len(current["events"])
                if current["status"] in {"completed", "failed"}:
                    yield "event: end\ndata: " + json.dumps({"status": current["status"]}) + "\n\n"
                    return
                await asyncio.sleep(0.4)
        return StreamingResponse(stream(), media_type="text/event-stream")

    # -- Operação HarnOS: quadro, despachante, modelos e custos, agentes ------- #
    @app.get("/api/v1/projects/{project_id}/ops/summary")
    async def ops_summary(project_id: str):
        return ops.summary(project_id)

    @app.get("/api/v1/projects/{project_id}/tasks")
    async def tasks(project_id: str, status: str = ""):
        return ops.tasks(project_id, status)

    @app.post("/api/v1/projects/{project_id}/tasks")
    async def create_task(project_id: str, payload: dict[str, Any]):
        return ops.create_task(project_id, payload)

    @app.get("/api/v1/projects/{project_id}/tasks/{card_id}")
    async def task(project_id: str, card_id: str):
        return ops.task(project_id, card_id)

    @app.post("/api/v1/projects/{project_id}/tasks/{card_id}/{action}")
    async def task_action(project_id: str, card_id: str, action: str):
        if action not in {"approve", "cancel", "retry"}:
            raise HTTPException(status_code=404, detail="Ação não suportada")
        return ops.task_action(project_id, card_id, action)

    @app.get("/api/v1/projects/{project_id}/dispatcher")
    async def dispatcher(project_id: str):
        return ops.dispatcher(project_id)

    @app.post("/api/v1/projects/{project_id}/dispatcher/{action}")
    async def dispatcher_action(project_id: str, action: str, response: Response,
                                payload: dict[str, Any] | None = None):
        if action == "start":
            return ops.dispatcher_toggle(project_id, True, payload)
        if action == "stop":
            return ops.dispatcher_toggle(project_id, False, payload)
        if action == "step":
            response.status_code = 202
            return ops.dispatcher_step(project_id, payload)
        raise HTTPException(status_code=404, detail="Ação não suportada")

    @app.get("/api/v1/projects/{project_id}/models")
    async def models(project_id: str):
        return ops.models(project_id)

    @app.post("/api/v1/projects/{project_id}/models/{alias}/test")
    async def test_model(project_id: str, alias: str, payload: dict[str, Any] | None = None):
        return ops.test_model(project_id, alias, payload)

    @app.get("/api/v1/projects/{project_id}/agents")
    async def agents(project_id: str):
        return ops.agents(project_id)

    static = _static_dir()

    @app.get("/")
    async def index():
        return FileResponse(static / "index.html")

    @app.get("/{path:path}")
    async def frontend(path: str):
        candidate = (static / path).resolve()
        if candidate.is_file() and static.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(static / "index.html")

    return app


def run_ui(project: str = ".", port: int = 8765, open_browser: bool = True) -> None:
    try:
        import uvicorn
    except ImportError as exc:  # pragma: no cover - depende do extra ui
        raise RuntimeError('Instale a interface: pip install -e ".[ui]"') from exc
    control = ControlPlane()
    control.register_project(project)
    # Útil para automação local controlada; em uso normal o token continua aleatório.
    token = os.environ.get("HARNESS_UI_SESSION_TOKEN") or secrets.token_urlsafe(32)
    url = f"http://127.0.0.1:{port}/?token={token}"
    print(f"Painel local: {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    uvicorn.run(create_app(control, token), host="127.0.0.1", port=port, log_level="warning")
