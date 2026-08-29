"""State file: o que está de fato aplicado. Base de drift e teardown."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

STATE_VERSION = 1


class StateLockError(RuntimeError):
    """Levantada quando outro processo detém o lock de state."""


def lock_path(project_dir: str | Path) -> Path:
    return state_path(project_dir).parent / "state.lock"


@contextlib.contextmanager
def state_lock(project_dir: str | Path, *, timeout: float = 0.0,
               stale_after: float = 3600.0):
    """Lock de escrita do state para evitar apply concorrente corrompendo o arquivo.

    Criação atômica via O_CREAT|O_EXCL (funciona em Windows e POSIX). Se o lock
    já existe e está mais velho que ``stale_after`` (processo morto sem liberar),
    é considerado obsoleto e removido. ``HARNESS_NO_LOCK=1`` desativa (para testes).
    """
    if os.environ.get("HARNESS_NO_LOCK") == "1":
        yield
        return
    p = lock_path(project_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {int(time.time())}\n".encode())
            finally:
                os.close(fd)
            break
        except FileExistsError:
            try:
                age = time.time() - p.stat().st_mtime
            except OSError:
                age = 0.0
            if age > stale_after:
                with contextlib.suppress(OSError):
                    p.unlink()
                continue
            if timeout and time.monotonic() < deadline:
                time.sleep(0.2)
                continue
            raise StateLockError(
                f"state travado por outro apply ({p}). Se tiver certeza de que "
                f"nenhum apply está rodando, remova o arquivo e tente de novo."
            )
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            p.unlink()


def config_hash(rendered: dict[str, Any]) -> str:
    canon = json.dumps(rendered, sort_keys=True, ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canon.encode("utf-8")).hexdigest()


def state_path(project_dir: str | Path) -> Path:
    return Path(project_dir) / ".harness" / "state.json"


def load_state(project_dir: str | Path) -> dict[str, Any]:
    p = state_path(project_dir)
    if not p.exists():
        return {"version": STATE_VERSION, "resources": {}}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        # State corrompido (write interrompido, disco cheio): preserva o arquivo
        # para inspeção e recomeça vazio em vez de abortar todo comando.
        corrupt = p.with_suffix(".json.corrupt")
        try:
            p.replace(corrupt)
        except OSError:
            pass
        return {"version": STATE_VERSION, "resources": {}}


def save_state(project_dir: str | Path, state: dict[str, Any]) -> None:
    p = state_path(project_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    # Escrita atômica: grava em .tmp e renomeia, para nunca deixar um
    # state.json truncado se o processo cair no meio da gravação.
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
