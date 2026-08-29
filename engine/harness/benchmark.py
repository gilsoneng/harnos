"""Benchmark local, reprodutível e sem dependência do Langfuse."""
from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean, median
from typing import Any, Callable

import yaml


class BenchmarkError(RuntimeError):
    pass


def _now() -> float: return time.time()
def _id(prefix: str) -> str: return f"{prefix}_{uuid.uuid4().hex[:12]}"
def _json(value: Any) -> str: return json.dumps(value, ensure_ascii=False, sort_keys=True)
def _hash(value: Any) -> str: return hashlib.sha256(_json(value).encode()).hexdigest()


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cached: int = 0
    confidence: str = "estimated"


class BenchmarkStore:
    def __init__(self, root: Path):
        self.root = root
        self.dir = root / ".harness" / "benchmarks"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = self.dir / "benchmarks.sqlite3"
        self.artifacts = self.dir / "artifacts"
        self.artifacts.mkdir(exist_ok=True)
        self._migrate()

    def connect(self):
        conn = sqlite3.connect(self.db, timeout=20)
        conn.row_factory = sqlite3.Row
        return conn

    def _migrate(self):
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS comparisons(id TEXT PRIMARY KEY, payload TEXT NOT NULL, state TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, comparison_id TEXT NOT NULL, state TEXT NOT NULL, payload TEXT NOT NULL, created_at REAL NOT NULL, finished_at REAL);
            CREATE TABLE IF NOT EXISTS results(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, payload TEXT NOT NULL);
            """)

    def put(self, table: str, identifier: str, payload: dict[str, Any], state: str | None = None):
        now = _now()
        with self.connect() as db:
            if table == "comparisons":
                db.execute("INSERT INTO comparisons VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,state=excluded.state,updated_at=excluded.updated_at", (identifier, _json(payload), state or payload.get("state", "draft"), now, now))
            else:
                db.execute(f"INSERT INTO {table}(id,payload,created_at) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (identifier, _json(payload), now))

    def list(self, table: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            return [json.loads(row["payload"]) | {"id": row["id"], "state": row["state"]} if table == "comparisons" else json.loads(row["payload"]) | {"id": row["id"]} for row in db.execute(f"SELECT * FROM {table} ORDER BY created_at DESC")]

    def get(self, table: str, identifier: str) -> dict[str, Any]:
        with self.connect() as db:
            row = db.execute(f"SELECT * FROM {table} WHERE id=?", (identifier,)).fetchone()
        if not row: raise BenchmarkError("Registro de benchmark não encontrado")
        return json.loads(row["payload"]) | {"id": row["id"], **({"state": row["state"]} if "state" in row.keys() else {})}

    def create_run(self, comparison_id: str, payload: dict[str, Any]) -> str:
        rid = _id("run")
        with self.connect() as db: db.execute("INSERT INTO runs VALUES(?,?,?,?,?,NULL)", (rid, comparison_id, "queued", _json(payload), _now()))
        return rid

    def update_run(self, rid: str, state: str, payload: dict[str, Any]):
        with self.connect() as db: db.execute("UPDATE runs SET state=?,payload=?,finished_at=? WHERE id=?", (state, _json(payload), _now() if state not in {"queued", "running"} else None, rid))

    def run(self, rid: str) -> dict[str, Any]:
        with self.connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone(); results = db.execute("SELECT payload FROM results WHERE run_id=?", (rid,)).fetchall()
        if not row: raise BenchmarkError("Execução não encontrada")
        return json.loads(row["payload"]) | {"id": rid, "state": row["state"], "results": [json.loads(x[0]) for x in results]}

    def add_result(self, rid: str, payload: dict[str, Any]):
        with self.connect() as db: db.execute("INSERT INTO results(run_id,payload) VALUES(?,?)", (rid, _json(payload)))


def suite_dir(root: Path) -> Path:
    target = root / "benchmarks"; target.mkdir(exist_ok=True); return target


def validate_suite(data: dict[str, Any]) -> dict[str, Any]:
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases: raise BenchmarkError("A suite precisa conter ao menos um caso")
    ids: set[str] = set()
    for case in cases:
        if not isinstance(case, dict) or not case.get("id") or case.get("type", "prompt") not in {"prompt", "agent"}: raise BenchmarkError("Caso de benchmark inválido")
        if case["id"] in ids: raise BenchmarkError("IDs de caso devem ser únicos")
        if not case.get("input"): raise BenchmarkError(f"Caso '{case['id']}' sem entrada")
        ids.add(case["id"])
    return {"valid": True, "cases": len(cases), "digest": _hash(data)}


def read_suite(root: Path, name: str) -> dict[str, Any]:
    path = suite_dir(root) / f"{Path(name).stem}.yaml"
    if not path.is_file(): raise BenchmarkError("Suite não encontrada")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    validate_suite(data); return data | {"id": path.stem, "revision": _hash(data), "path": str(path)}


def redact_text(value: str) -> str:
    return re.sub(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s]+", r"\1=[redacted]", value)


def token_estimate(text: str) -> int: return max(1, len(text) // 4)


def objective(case: dict[str, Any], text: str, workspace: Path | None = None) -> tuple[float, list[str]]:
    checks, score = [], 100.0
    expected = case.get("expected", {}) or {}
    if expected.get("contains"):
        ok = all(item.lower() in text.lower() for item in expected["contains"]); checks.append("contains" if ok else "contains:failed"); score = score if ok else 0
    if expected.get("regex"):
        ok = bool(re.search(expected["regex"], text, re.S)); checks.append("regex" if ok else "regex:failed"); score = score if ok else 0
    if expected.get("files") and workspace:
        ok = all((workspace / item).exists() for item in expected["files"]); checks.append("files" if ok else "files:failed"); score = score if ok else 0
    return score, checks


def run_litellm(model: dict[str, Any], prompt: str, system: str, env: dict[str, str]) -> tuple[str, Usage, float]:
    url = env.get("HARNESS_LITELLM_URL", "http://127.0.0.1:4000").rstrip("/") + "/v1/chat/completions"
    headers = {"Content-Type": "application/json"}
    if env.get("LITELLM_MASTER_KEY"): headers["Authorization"] = "Bearer " + env["LITELLM_MASTER_KEY"]
    body = {"model": model.get("modelRef", "fast"), "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}], "max_tokens": int(model.get("maxTokens", 1200))}
    started = time.perf_counter(); request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=float(model.get("timeout", 90))) as response: payload = json.load(response)
    usage = payload.get("usage") or {}; return payload["choices"][0]["message"].get("content", ""), Usage(int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), int(usage.get("cached_tokens", 0)), "exact" if usage else "estimated"), (time.perf_counter() - started) * 1000


def run_external(executor: str, model: dict[str, Any], prompt: str, workspace: Path) -> tuple[str, Usage, float]:
    commands = {"codex": ["codex", "exec", "--json", "--ephemeral", "--sandbox", "workspace-write", "--model", model.get("modelRef", ""), "--cd", str(workspace), prompt], "claude": ["claude", "-p", prompt, "--output-format", "stream-json", "--model", model.get("modelRef", "")], "cursor": ["cursor-agent", "--print", prompt, "--output-format", "stream-json", "--model", model.get("modelRef", "")], "opencode": ["opencode", "run", prompt, "--format", "json", "--dir", str(workspace), "--model", model.get("modelRef", "")]}
    if executor not in commands or not shutil.which(commands[executor][0]): raise BenchmarkError(f"Executor '{executor}' não disponível")
    started = time.perf_counter(); proc = subprocess.run([item for item in commands[executor] if item != ""], cwd=workspace, capture_output=True, text=True, timeout=float(model.get("timeout", 300)), check=False)
    if proc.returncode: raise BenchmarkError(redact_text(proc.stderr[-800:] or "executor falhou"))
    output = proc.stdout; return output, Usage(token_estimate(prompt), token_estimate(output), confidence="estimated"), (time.perf_counter() - started) * 1000


def cost(usage: Usage, pricing: dict[str, Any]) -> float:
    return (usage.input * float(pricing.get("inputPerMillion", 0)) + usage.output * float(pricing.get("outputPerMillion", 0)) + usage.cached * float(pricing.get("cachedPerMillion", 0))) / 1_000_000


def aggregate(results: list[dict[str, Any]], weights: dict[str, float]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in results:
        if not item.get("warmup"): grouped.setdefault(item["variantId"], []).append(item)
    summary = []
    for vid, rows in grouped.items():
        quality, money, latency, tokens = [mean([float(row[key]) for row in rows]) for key in ("quality", "cost", "latencyMs", "tokens")]
        summary.append({"variantId": vid, "runs": len(rows), "quality": quality, "cost": money, "latencyMs": latency, "tokens": tokens, "successRate": mean([1 if row["success"] else 0 for row in rows]) * 100, "p95LatencyMs": sorted([row["latencyMs"] for row in rows])[max(0, int(len(rows) * .95) - 1)], "medianLatencyMs": median([row["latencyMs"] for row in rows])})
    for item in summary:
        item["qualityPerDollar"] = item["quality"] / item["cost"] if item["cost"] else None; item["qualityPerKTokens"] = item["quality"] / item["tokens"] * 1000 if item["tokens"] else None
        score = weights.get("quality", 50) * item["quality"] + weights.get("cost", 15) * (100 / (1 + item["cost"])) + weights.get("latency", 15) * (100000 / (100000 + item["latencyMs"])) + weights.get("tokens", 10) * (100000 / (100000 + item["tokens"])) + weights.get("reliability", 10) * item["successRate"]
        item["score"] = round(score / max(1, sum(weights.values())), 2)
    return sorted(summary, key=lambda item: item["score"], reverse=True)

