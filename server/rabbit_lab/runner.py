"""Execute learner code: ``python main.py`` with the broker connection in the environment.

The runner can work in-process (dev) or as its own service (compose), so untrusted
code is isolated from the API with its own resource limits and network.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import AsyncIterator

import httpx

MAX_OUTPUT_LINES = 1500
MAX_LINE_CHARS = 4000


def _limits(memory_mb: int | None, cpu_s: int):
    def apply() -> None:  # pragma: no cover - runs in the child
        try:
            import resource

            if memory_mb:  # Go programs reserve huge virtual memory; they use GOMEMLIMIT instead
                resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 1024 * 1024,) * 2)
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
            resource.setrlimit(resource.RLIMIT_NPROC, (256, 256))
        except Exception:
            pass
        os.setsid()

    return apply


log = logging.getLogger(__name__)


async def execute_local(
    code: str,
    env: dict[str, str],
    *,
    timeout: float = 20,
    memory_mb: int = 512,
    files: dict[str, str] | None = None,
) -> AsyncIterator[dict]:
    """Run learner code as ``python main.py`` in a throwaway directory.

    The broker connection comes from the environment (``AMQP_URL`` and friends), so the
    learner's code connects to RabbitMQ exactly the way a service would in production."""
    workdir = Path(tempfile.mkdtemp(prefix="rabbitmq-lab-run-"))
    (workdir / "main.py").write_text(code)
    for name, text in (files or {}).items():
        if "/" in name or name.startswith("."):
            continue
        (workdir / name).write_text(text)
    child_env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(workdir),
        "LANG": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        # pika 1.5 marks BlockingConnection deprecated; it's still what most services run.
        "PYTHONWARNINGS": "ignore::DeprecationWarning",
    } | env
    started = time.monotonic()
    queue: asyncio.Queue = asyncio.Queue()
    lines = 0
    pumps: list[asyncio.Task] = []

    async def pump(stream: asyncio.StreamReader, name: str) -> None:
        while True:
            raw = await stream.readline()
            if not raw:
                break
            await queue.put({"type": "output", "stream": name, "text": raw.decode(errors="replace").rstrip("\n")[:MAX_LINE_CHARS], "t": round((time.monotonic() - started) * 1000)})

    def drain() -> list[dict]:
        nonlocal lines
        out = []
        while not queue.empty():
            item = queue.get_nowait()
            lines += 1
            if lines <= MAX_OUTPUT_LINES:
                out.append(item)
            elif lines == MAX_OUTPUT_LINES + 1:
                out.append({"type": "output", "stream": "system", "text": f"… output truncated after {MAX_OUTPUT_LINES} lines"})
        return out

    program = None
    code_ = -1
    try:
        yield {"type": "start", "command": "python main.py"}
        program = await asyncio.create_subprocess_exec(
            sys.executable, "main.py", cwd=workdir, env=child_env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            preexec_fn=_limits(memory_mb, int(timeout) + 15),
        )
        pumps.append(asyncio.create_task(pump(program.stdout, "stdout")))  # type: ignore[arg-type]
        pumps.append(asyncio.create_task(pump(program.stderr, "stderr")))  # type: ignore[arg-type]
        deadline = started + timeout
        timed_out = False
        while True:
            try:
                code_ = await asyncio.wait_for(program.wait(), timeout=0.1)
                break
            except asyncio.TimeoutError:
                for item in drain():
                    yield item
                if time.monotonic() > deadline:
                    timed_out = True
                    try:
                        os.killpg(program.pid, 9)
                    except ProcessLookupError:
                        pass
                    code_ = -9
                    break
        await asyncio.sleep(0.1)
        for item in drain():
            yield item
        if timed_out:
            yield {"type": "output", "stream": "system", "text": f"Stopped: the program ran longer than {timeout:g}s."}
    finally:
        if program is not None and program.returncode is None:
            try:
                os.killpg(program.pid, 9)
            except ProcessLookupError:
                pass
        for t in pumps:
            t.cancel()
        shutil.rmtree(workdir, ignore_errors=True)
    yield {"type": "exit", "code": code_, "duration_ms": round((time.monotonic() - started) * 1000, 1)}


async def execute_remote(url: str, code: str, env: dict[str, str], *, timeout: float = 20, **extra) -> AsyncIterator[dict]:
    payload = {"code": code, "env": env, "timeout": timeout} | extra
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout + 15, connect=5)) as client:
        try:
            async with client.stream("POST", url.rstrip("/") + "/exec", json=payload) as r:
                if r.status_code != 200:
                    yield {"type": "output", "stream": "system", "text": f"Runner returned HTTP {r.status_code}"}
                    yield {"type": "exit", "code": -1, "duration_ms": 0}
                    return
                async for line in r.aiter_lines():
                    if line.strip():
                        yield json.loads(line)
        except httpx.HTTPError as e:
            yield {"type": "output", "stream": "system", "text": f"Could not reach the runner at {url}: {type(e).__name__}"}
            yield {"type": "exit", "code": -1, "duration_ms": 0}


from pydantic import BaseModel


class ExecRequest(BaseModel):
    code: str
    env: dict[str, str] = {}
    timeout: float = 20
    files: dict[str, str] | None = None


def create_runner_app():
    """Stand-alone runner service: ``python -m rabbit_lab runner``."""
    from fastapi import FastAPI
    from fastapi.responses import StreamingResponse

    app = FastAPI(title="RabbitMQ Lab runner")
    max_timeout = float(os.getenv("RABBIT_LAB_RUN_TIMEOUT", "30"))
    semaphore = asyncio.Semaphore(int(os.getenv("RABBIT_LAB_RUNNER_CONCURRENCY", "4")))

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"ok": True}

    @app.post("/exec")
    async def exec_(req: ExecRequest):
        async def stream():
            async with semaphore:
                async for ev in execute_local(
                    req.code, req.env, timeout=min(req.timeout, max_timeout), files=req.files,
                ):
                    yield json.dumps(ev) + "\n"

        return StreamingResponse(stream(), media_type="application/x-ndjson")

    return app
