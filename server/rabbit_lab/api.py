"""The RabbitMQ Lab API: lessons, runs against the cluster, the ledger, queries, the console and the scenario."""

from __future__ import annotations

import asyncio
import re
import json
import logging
import math
import time
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, auth, checks, intellisense, runner
from .broker import Broker
from .events import EventListener
from .runs import Lifecycle
from .config import Settings
from .db import create_db
from .drills import Drills, scalar
from .plugins import Registry
from .store import Run, Store

log = logging.getLogger("rabbit_lab")


class RunRequest(BaseModel):
    lesson: str
    code: str


class CodeAtRequest(BaseModel):
    code: str
    offset: int


class QueryRequest(BaseModel):
    backend: str
    language: str
    query: str
    lesson: str | None = None
    range_s: int = 900


class AnswerRequest(BaseModel):
    question: str
    answer: str | list[str]


class ChaosRequest(BaseModel):
    """Fault settings, passed through to the scenario service (see the shop's Chaos model)."""

    model_config = {"extra": "allow"}
    latency_ms: int | None = None
    error_rate: float | None = None


class LoadRequest(BaseModel):
    rps: float


class ConsoleRequest(BaseModel):
    line: str
    node: str = "rmq1"


def deep_merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


_NUMBER_WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def _clean(text: str) -> str:
    return " ".join(str(text).strip().strip("`'\"").replace("`", "").lower().split())


def _first_number(text: str) -> float | None:
    t = _clean(text)
    m = re.search(r"-?(\d+(?:\.\d*)?|\.\d+)\s*(%?)", t)
    if m:
        v = float(m.group(1))
        return v / 100 if m.group(2) else v
    for word in re.findall(r"[a-z]+", t):
        if word in _NUMBER_WORDS:
            return float(_NUMBER_WORDS[word])
    return None


def free_text_matches(given: object, expected: object) -> bool:
    """A typed answer: case, spacing, quotes and backticks don't matter. If the
    expected answer is a number, any way of writing it counts: "503",
    "HTTP 503", "four", ".4", "0.40", "40%" (for 0.4 or 40)."""
    if isinstance(given, list):
        given = " ".join(map(str, given))
    if _clean(given) == _clean(expected):
        return True
    try:
        want = float(str(expected).strip().rstrip("%"))
    except ValueError:
        return False
    got = _first_number(str(given))
    if got is None:
        return False
    return any(abs(g - want) <= 1e-9 * max(1.0, abs(want)) for g in (got, got * 100))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    registry = Registry.load(settings.plugins_dir, settings.backends, settings.lesson_packs, settings.scenarios)
    store = Store()
    http = httpx.AsyncClient(timeout=3.0)
    broker = Broker(settings.mgmt_url, settings.mgmt_user, settings.mgmt_password, settings.amqp_host, settings.amqp_port)
    from .controller import ControllerClient
    controller = ControllerClient(settings.controller_url, http) if settings.controller_url else None
    lifecycle = Lifecycle(broker, settings, controller)
    from .workspaces import Workspaces
    workspaces = Workspaces(broker, controller, settings)
    health_cache: dict[str, Any] = {"t": 0.0, "value": None}

    app = FastAPI(title="RabbitMQ Lab", version=__version__)
    db = create_db(settings.database_url)
    app.state.settings, app.state.registry, app.state.store, app.state.db = settings, registry, store, db
    app.state.broker, app.state.controller = broker, controller
    auth.install(app, settings, db)
    # Who changed the shared scenario, and when lesson-applied faults expire.
    scenario_changes: dict[str, dict] = {}

    for err in registry.errors:
        log.error("plugin error: %s", err)

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        await http.aclose()
        await broker.close()
        for b in registry.enabled_backends:
            if b.adapter:
                await b.adapter.close()

    # ------------------------------------------------------------ helpers
    mtime = {"v": registry.lessons_mtime() if settings.reload else 0.0}

    def maybe_reload() -> None:
        if not settings.reload:
            return
        current = registry.lessons_mtime()
        if current != mtime["v"]:
            mtime["v"] = current
            registry.reload_packs(settings.lesson_packs)
            log.info("lesson packs reloaded")

    def lesson_or_404(lesson_id: str):
        maybe_reload()
        lesson = registry.lesson(lesson_id)
        if not lesson:
            raise HTTPException(404, f"No lesson {lesson_id}")
        return lesson

    def visible_env(lesson) -> dict[str, str]:
        """What the learner's program gets, with placeholders for the per-run secrets."""
        fake = Run(id="<id>", lesson=lesson.id, code="")
        fake.vhost = fake.user = "run-<id>"
        fake.password = "<password>"
        return lifecycle.env(fake, lesson)

    def on_event(vhost: str | None, ev: dict) -> None:
        run = store.for_vhost(vhost) if vhost else None
        if run is not None:
            run.add_event(ev)
        if vhost:
            workspaces.on_event(vhost, ev)

    @app.on_event("startup")
    async def _start_broker_watchers() -> None:
        if settings.environment != "unit":
            EventListener(settings.amqp_host, settings.amqp_port, settings.mgmt_user, settings.mgmt_password, on_event).start()
            asyncio.create_task(lifecycle.sweep())

    async def finish_with_checks(run: Run, lesson) -> None:
        lesson_checks = [c for c in lesson.checks() if c["type"] not in checks.DEFERRED]
        ctx = {"collecting": True, "output": run.output, "exit_code": run.exit_code}
        run.checks = checks.evaluate(lesson_checks, run.broker(), ctx)
        run.emit("status")
        try:
            await lifecycle.collect(run, lesson)
        except Exception as e:
            log.exception("collect failed for %s", run.id)
            line = {"stream": "system", "text": f"Could not read the broker after the run: {e}"}
            run.output.append(line)
        ctx = {"collecting": False, "output": run.output, "exit_code": run.exit_code}
        run.checks = checks.evaluate(lesson_checks, run.broker(), ctx)
        run.status = "done" if run.exit_code == 0 else "error"
        run.emit("status")
        try:
            await db.save_run(run.user_id, run.summary() | {"code": run.code})
        except Exception:
            log.exception("could not save run %s", run.id)

    async def drive_config(run: Run, lesson) -> None:
        """A config lesson: boot a throwaway node with the learner's rabbitmq.conf, read what it applied."""
        def say(text: str, stream: str = "system") -> None:
            line = {"stream": stream, "text": text, "t": run.ms()}
            run.output.append(line)
            run.emit("output", line)

        run.status = "running"
        run.emit("status")
        if not controller:
            say("This deployment has no controller, so it can't boot a sandbox node.")
            run.exit_code = -1
            await finish_with_checks(run, lesson)
            return
        spec = dict(lesson.meta.get("sandbox") or {})
        sid = f"cfg-{run.id[:10]}"
        spec["config"] = run.code
        spec["nodes"] = 1
        t0 = time.time()
        say("booting a sandbox node with your rabbitmq.conf ...")
        try:
            await controller.sandbox("POST", sid, spec)
            status = None
            while time.time() - t0 < float(spec.get("boot_timeout", 75)):
                await asyncio.sleep(2)
                state = await controller.sandbox("GET", sid)
                if state["nodes"] and state["nodes"][0]["container"] != "running":
                    break
                r = await controller.exec("sbx1", ["rabbitmq-diagnostics", "-q", "status", "--formatter", "json"], sandbox=sid, timeout=15)
                if r.get("code") == 0:
                    try:
                        out = r["output"]
                        status = json.loads(out[out.index("{"):out.rindex("}") + 1])
                        break
                    except ValueError:
                        pass
            if status is None:
                logs = await controller.sandbox_logs(sid, tail=40)
                say(f"The node did not start (container {logs['container']}). Its last log lines:")
                for ln in logs["logs"].splitlines()[-40:]:
                    say(ln, "stderr")
                run.exit_code = 1
            else:
                say(f"node rabbit@sbx1 up in {time.time() - t0:.0f} s; RabbitMQ {status.get('rabbitmq_version')}")
                for cmd in lesson.meta.get("after_boot") or []:
                    r = await controller.exec("sbx1", cmd, sandbox=sid, timeout=30)
                    say(f"$ {' '.join(cmd)}")
                    for ln in r.get("output", "").splitlines()[-30:]:
                        say(ln, "stdout")
                run.nodes = [{"name": "rabbit@sbx1", "running": True, **status}]
                run.exit_code = 0
        except Exception as e:
            log.exception("config run %s failed", run.id)
            say(f"Sandbox error: {e}")
            run.exit_code = -1
        finally:
            run.duration_ms = int((time.time() - t0) * 1000)
            try:
                await controller.sandbox("DELETE", sid)
            except Exception:
                pass
        lesson_checks = [c for c in lesson.checks() if c["type"] not in checks.DEFERRED]
        run.checks = checks.evaluate(lesson_checks, run.broker(), {"collecting": False, "output": run.output, "exit_code": run.exit_code})
        run.status = "done" if run.exit_code == 0 else "error"
        run.emit("status")
        try:
            await db.save_run(run.user_id, run.summary() | {"code": run.code})
        except Exception:
            log.exception("could not save run %s", run.id)

    async def drive(run: Run, lesson) -> None:
        if lesson.kind == "config":
            await drive_config(run, lesson)
            return
        rt = lesson.meta.get("runtime") or {}
        timeout = min(float(rt.get("timeout", settings.run_timeout)), settings.run_timeout * 2)
        run.status = "running"
        run.emit("status")
        try:
            await lifecycle.setup(run, lesson)
        except Exception as e:
            log.exception("setup failed for %s", run.id)
            line = {"stream": "system", "text": f"Could not prepare a vhost for this run: {e}. Is the cluster up?"}
            run.output.append(line)
            run.emit("output", line)
            run.exit_code, run.status = -1, "error"
            run.emit("status")
            return
        env = lifecycle.env(run, lesson)
        line = {"stream": "system", "text": f"vhost {run.vhost} ready", "t": 0}
        run.output.append(line)
        run.emit("output", line)
        files = {name: f["content"] for name, f in lesson.files.items() if name not in ("starter", "solution") and f.get("content") is not None and f.get("ship", True)}
        events = (
            runner.execute_remote(settings.runner_url, run.code, env, timeout=timeout, files=files or None)
            if settings.runner_url
            else runner.execute_local(run.code, env, timeout=timeout, files=files or None)
        )
        stop = asyncio.Event()
        watcher = asyncio.create_task(lifecycle.watch(run, lesson, stop))
        try:
            async for ev in events:
                if ev["type"] == "output":
                    line = {"stream": ev["stream"], "text": ev["text"], "t": ev.get("t")}
                    run.output.append(line)
                    run.emit("output", line)
                elif ev["type"] == "start":
                    line = {"stream": "system", "text": f"$ {ev['command']}", "t": 0}
                    run.output.append(line)
                    run.emit("output", line)
                elif ev["type"] == "exit":
                    run.exit_code = ev["code"]
                    run.duration_ms = ev["duration_ms"]
        except Exception as e:  # runner crashed
            log.exception("run %s failed", run.id)
            line = {"stream": "system", "text": f"Runner error: {e}"}
            run.output.append(line)
            run.emit("output", line)
            run.exit_code = -1
        finally:
            stop.set()
            await watcher
        run.status = "collecting"
        run.emit("status")
        await finish_with_checks(run, lesson)

    # ------------------------------------------------------------ ledger: where consumers apply side effects
    def ledger_run(run_id: str) -> Run:
        run = store.get(run_id)
        if not run:
            raise HTTPException(404, "Unknown run")
        return run

    @app.post("/ledger/{run_id}/apply")
    async def ledger_apply(run_id: str, body: dict) -> JSONResponse:
        """Apply one side effect (charge a card, send an email). Lessons configure failures."""
        run = ledger_run(run_id)
        from .ledger import decide
        outcome, status, delay = decide(run, body)
        if delay:
            await asyncio.sleep(delay)
        entry = {"id": str(body.get("id")), "key": body.get("key"), "seq": body.get("seq"), "data": body.get("data"), "outcome": outcome, "t": run.ms(),
                 "attempt": sum(1 for e in run.ledger if e["id"] == str(body.get("id"))) + 1}
        if len(run.ledger) < 20000:
            run.ledger.append(entry)
        run.emit("broker")
        return JSONResponse({"outcome": outcome, "attempt": entry["attempt"]}, status_code=status)

    @app.get("/ledger/{run_id}")
    async def ledger_list(run_id: str) -> list[dict]:
        return ledger_run(run_id).ledger

    @app.api_route("/ledger/{run_id}/kv/{key}", methods=["GET", "PUT", "DELETE"])
    async def ledger_kv(run_id: str, key: str, request: Request) -> JSONResponse:
        """A tiny durable key-value store: the consumer's "database" for dedup and checkpoints."""
        run = ledger_run(run_id)
        if request.method == "PUT":
            data = await request.body()
            run.kv[key] = data.decode() if data else "1"
            return JSONResponse({"ok": True})
        if request.method == "DELETE":
            run.kv.pop(key, None)
            return JSONResponse({"ok": True})
        if key not in run.kv:
            return JSONResponse({"found": False}, status_code=404)
        return JSONResponse({"found": True, "value": run.kv[key]})

    # ------------------------------------------------------------ meta
    # ------------------------------------------------------------ editor intelligence
    @app.post("/api/code/complete")
    async def code_complete(req: CodeAtRequest) -> dict:
        return await intellisense.complete(req.code, req.offset)

    @app.post("/api/code/signature")
    async def code_signature(req: CodeAtRequest) -> dict:
        return {"signature": await intellisense.signatures(req.code, req.offset)}

    @app.post("/api/code/hover")
    async def code_hover(req: CodeAtRequest) -> dict:
        return {"hover": await intellisense.hover(req.code, req.offset)}

    @app.on_event("startup")
    async def _warm_intellisense() -> None:
        asyncio.create_task(intellisense.warm_up())

    @app.on_event("startup")
    async def _reap_sandboxes() -> None:
        async def loop() -> None:
            while True:
                await asyncio.sleep(120)
                try:
                    await workspaces.reap()
                except Exception as e:  # never let the reaper die
                    log.warning("sandbox reaper: %s", e)
        asyncio.create_task(loop())

    @app.get("/api/meta")
    async def meta() -> dict:
        scenario = registry.scenario()
        return {
            "version": __version__,
            "backends": [b.public() for b in registry.backends.values()],
            "scenario": scenario.public() if scenario else None,
            "runs_enabled": settings.runs_enabled,
            "runner": "remote" if settings.runner_url else "local",
            "nodes": settings.nodes,
            "management_url": settings.public_mgmt_url,
            "grafana_url": settings.grafana_url,
            "controller": bool(settings.controller_url),
            "plugin_errors": registry.errors,
            "capabilities": sorted(registry.capabilities()),
            "intellisense": intellisense.available(),
        }

    @app.get("/api/health")
    async def health() -> dict:
        if health_cache["value"] and time.monotonic() - health_cache["t"] < 3:
            return health_cache["value"]

        async def cluster() -> dict:
            try:
                nodes = await asyncio.wait_for(broker.nodes(), timeout=3)
                up = [n["name"] for n in nodes if n["running"]]
                return {"ok": bool(up), "detail": f"{len(up)}/{len(nodes)} nodes running", "nodes": nodes}
            except Exception as e:
                return {"ok": False, "detail": f"management API unreachable ({type(e).__name__})"}

        async def backend(b) -> tuple[str, dict]:
            try:
                return b.id, await asyncio.wait_for(b.adapter.health(), timeout=4)
            except Exception as e:
                return b.id, {"_": {"ok": False, "detail": type(e).__name__}}

        async def runner_health() -> dict:
            if not settings.runner_url:
                return {"ok": True, "detail": "in-process", "mode": "local"}
            try:
                r = await http.get(settings.runner_url.rstrip("/") + "/healthz", timeout=2)
                return {"ok": r.status_code == 200, "detail": f"HTTP {r.status_code}", "mode": "remote"}
            except httpx.HTTPError as e:
                return {"ok": False, "detail": type(e).__name__, "mode": "remote"}

        results = await asyncio.gather(cluster(), runner_health(), *(backend(b) for b in registry.enabled_backends))
        value = {"cluster": results[0], "runner": results[1], "backends": dict(results[2:])}
        health_cache.update(t=time.monotonic(), value=value)
        return value

    @app.get("/api/course")
    async def course() -> list[dict]:
        maybe_reload()
        return registry.course()

    @app.get("/api/lessons/{pack}/{slug}")
    async def lesson(pack: str, slug: str) -> dict:
        lesson = lesson_or_404(f"{pack}/{slug}")
        return lesson.public() | {"env": visible_env(lesson) if lesson.kind == "code" else {}}

    @app.get("/api/plugins")
    async def plugins() -> dict:
        return {
            "backends": [b.public() | {"path": str(b.path.relative_to(settings.plugins_dir))} for b in registry.backends.values()],
            "lesson_packs": [
                {"id": p.id, "title": p.manifest.get("title", p.id), "description": p.manifest.get("description", ""), "lessons": len(p.lessons), "requires": p.manifest.get("requires", {}), "path": str(p.path.relative_to(settings.plugins_dir))}
                for p in registry.packs.values()
            ],
            "scenarios": [s.public() | {"path": str(s.path.relative_to(settings.plugins_dir))} for s in registry.scenarios.values()],
            "check_types": sorted(set(checks.CHECKS) | checks.DEFERRED),
            "errors": registry.errors,
        }

    # ------------------------------------------------------------ runs
    def own_run(run_id: str, request: Request) -> Run:
        run = store.get(run_id)
        user = getattr(request.state, "user", None)
        if not run or (user and run.user_id not in (None, user.id) and user.role != "admin"):
            raise HTTPException(404, "Unknown run")
        return run

    @app.post("/api/runs")
    async def create_run(req: RunRequest, request: Request) -> dict:
        if not settings.runs_enabled:
            raise HTTPException(403, "Code execution is disabled on this deployment.")
        lesson = lesson_or_404(req.lesson)
        if len(req.code) > 100_000:
            raise HTTPException(413, "Code is too large.")
        user = request.state.user
        if settings.auth == "accounts" and store.active_for(user.id):
            raise HTTPException(429, "Your previous run is still going. Wait for it to finish.")
        run = store.create(lesson.id, req.code, user.id)
        asyncio.create_task(drive(run, lesson))
        return run.summary()

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str, request: Request) -> dict:
        return own_run(run_id, request).full()

    @app.get("/api/runs/{run_id}/events")
    async def run_events(run_id: str, request: Request):
        run = own_run(run_id, request)

        async def stream():
            q = run.subscribe()
            try:
                yield f"event: snapshot\ndata: {json.dumps(run.full(), default=str)}\n\n"
                last_b, dirty_b, dirty_status = 0.0, False, False
                while True:
                    try:
                        kind, data = await asyncio.wait_for(q.get(), timeout=0.25)
                        if kind == "output":
                            yield f"event: output\ndata: {json.dumps(data)}\n\n"
                        elif kind == "broker":
                            dirty_b = True
                        elif kind == "status":
                            dirty_status = True
                    except asyncio.TimeoutError:
                        pass
                    now = time.monotonic()
                    if dirty_b and now - last_b > 0.5:
                        yield f"event: broker\ndata: {json.dumps(run.broker() | {'live': run.live}, default=str)}\n\n"
                        dirty_b, last_b = False, now
                    if dirty_status:
                        yield f"event: status\ndata: {json.dumps(run.summary(), default=str)}\n\n"
                        dirty_status = False
                    if await request.is_disconnected():
                        break
                    if run.status in ("done", "error") and q.empty():
                        yield f"event: broker\ndata: {json.dumps(run.broker() | {'live': run.live}, default=str)}\n\n"
                        yield f"event: status\ndata: {json.dumps(run.summary(), default=str)}\n\n"
                        yield "event: end\ndata: {}\n\n"
                        break
            finally:
                run.unsubscribe(q)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------ queries
    def backend_or_404(backend_id: str):
        b = registry.backends.get(backend_id)
        if not b or not b.enabled or not b.adapter:
            raise HTTPException(404, f"Backend {backend_id} is not enabled")
        return b

    @app.post("/api/query")
    async def query(req: QueryRequest) -> dict:
        b = backend_or_404(req.backend)
        at_ms = int(time.time() * 1000)
        res = await b.adapter.query(req.language, req.query, at_ms=at_ms, range_s=req.range_s)
        if res is None:
            raise HTTPException(400, f"{b.title} does not support {req.language}")
        out = {"result": res.to_dict(), "checks": []}
        if req.lesson and not res.error:
            lesson = lesson_or_404(req.lesson)
            for c in lesson.checks():
                if c["type"] != "query":
                    continue
                out["checks"].append(await grade_query(c, b, req, res, at_ms))
        return out

    async def grade_query(c: dict, b, req: QueryRequest, res, at_ms: int) -> dict:  # noqa: C901
        must = c.get("must_include", [])
        missing = [m for m in must if m.lower() not in req.query.lower()]
        if missing:
            return checks.result(c, checks.FAIL, f"Your query should use {', '.join(f'`{m}`' for m in missing)}.")
        # Required shapes that may be written several ways, e.g. rate( or increase(.
        for need in c.get("must_match", []):
            if not re.search(need["pattern"], req.query, re.I | re.S):
                return checks.result(c, checks.FAIL, need["message"])
        # Known wrong approaches that can land within tolerance of the right number
        # on today's data (a 1% error ratio over successes vs over everything).
        for mistake in c.get("mistakes", []):
            if re.search(mistake["pattern"], req.query, re.I | re.S):
                return checks.result(c, checks.FAIL, mistake["message"])
        expect = c.get("expect", {})
        if "rows" in expect:
            ok, need = checks._count_ok(len(res.rows), expect["rows"])
            if not ok:
                return checks.result(c, checks.FAIL, f"Got {len(res.rows)} row(s), expected {need}. {c.get('hint', '')}".strip())
        for col in expect.get("columns", []):
            if col not in res.columns:
                return checks.result(c, checks.FAIL, f"Result has no `{col}` column (columns: {', '.join(res.columns) or 'none'}).")
        if expect.get("top") or "value" in expect:
            vcol = res.columns.index("value") if "value" in res.columns else len(res.columns) - 1
            numeric = [r for r in res.rows if isinstance(r[vcol], (int, float))]
            if not numeric:
                return checks.result(c, checks.FAIL, "The query returned no numbers.")
            top = max(numeric, key=lambda r: r[vcol])
            for label, want in (expect.get("top") or {}).items():
                if label not in res.columns:
                    return checks.result(c, checks.FAIL, f"Group by `{label}` so the answer shows which one stands out.")
                got = top[res.columns.index(label)]
                if str(got) != str(want):
                    return checks.result(c, checks.FAIL, f"Your query points at `{label}={got}`. " + c.get("hint", "Look again."))
            if "value" in expect and not checks._value_matches(top[vcol], expect["value"]):
                return checks.result(c, checks.FAIL, f"Your query returns {top[vcol]:.3g}. " + c.get("hint", "That doesn't show the problem yet."))
        if c.get("reference"):
            ref = await b.adapter.query(c.get("language", req.language), c["reference"], at_ms=at_ms, range_s=req.range_s)
            if ref is None or ref.error:
                return checks.result(c, checks.FAIL, "The reference query failed; is there data yet? Check the scenario traffic is running.")
            same, why = compare_results(res, ref, c)
            # Equivalent forms that a backend computes slightly differently (VictoriaMetrics'
            # rate() and increase() differ on sparse series), each evaluated at the same instant.
            for alt_q in c.get("alternatives", []) if not same else []:
                alt = await b.adapter.query(c.get("language", req.language), alt_q, at_ms=at_ms, range_s=req.range_s)
                if alt is not None and not alt.error and compare_results(res, alt, c)[0]:
                    same = True
                    break
            if not same:
                return checks.result(c, checks.FAIL, why + (f" {c['hint']}" if c.get("hint") else ""))
        return checks.result(c, checks.PASS, c.get("success", "Your query returns the right answer."))

    def compare_results(res, ref, c: dict) -> tuple[bool, str]:
        tol = float(c.get("tolerance", 0.02))
        ignore = set(c.get("ignore_columns", []))

        def norm(r) -> dict[tuple, list[float]]:
            idx = [i for i, col in enumerate(r.columns) if col not in ignore]
            value_cols = [i for i in idx if r.columns[i] in ("value",) or r.columns[i] in c.get("value_columns", [])]
            key_cols = [i for i in idx if i not in value_cols]
            out: dict[tuple, list[float]] = {}
            for row in r.rows:
                key = tuple(str(row[i]) for i in key_cols)
                vals = []
                for i in value_cols:
                    try:
                        vals.append(float(row[i]))
                    except (TypeError, ValueError):
                        vals.append(math.nan)
                out[key] = vals
            return out

        a, b_ = norm(res), norm(ref)
        if len(a) != len(b_):
            return False, f"Your query returns {len(a)} row(s); the expected answer has {len(b_)}."
        if set(a) != set(b_):
            return False, "The rows (label sets) differ from the expected answer. Check your grouping."
        for k, vals in a.items():
            for x, y in zip(vals, b_[k]):
                if math.isnan(x) and math.isnan(y):
                    continue
                if not math.isclose(x, y, rel_tol=tol, abs_tol=1e-9):
                    return False, f"Values differ (got {x:.4g}, expected {y:.4g})."
        return True, ""

    @app.api_route("/api/proxy/{backend_id}/{path:path}", methods=["GET", "POST"])
    async def proxy(backend_id: str, path: str, request: Request) -> Response:
        """Read-only passthrough declared by a backend's ``proxy`` manifest block."""
        b = backend_or_404(backend_id)
        spec = b.manifest.get("proxy") or {}
        if not spec or not any(path.startswith(prefix) for prefix in spec.get("allow", [])):
            raise HTTPException(403, "Path not allowed by the plugin's proxy rules")
        target = b.settings.get(spec.get("target", ""), "").rstrip("/")
        body = await request.body() if request.method == "POST" else None
        try:
            r = await http.request(request.method, f"{target}/{path}", params=dict(request.query_params), content=body, headers={"content-type": request.headers.get("content-type", "")} if body else None, timeout=8)
        except httpx.HTTPError as e:
            raise HTTPException(502, f"{b.title} unreachable: {type(e).__name__}")
        return Response(content=r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))

    @app.get("/api/suggest/{backend_id}")
    async def suggest(backend_id: str, language: str, kind: str = "metric", prefix: str = "") -> list[str]:
        b = backend_or_404(backend_id)
        return await b.adapter.suggest(language, kind, prefix)

    # ------------------------------------------------------------ quiz & verify
    @app.post("/api/lessons/{pack}/{slug}/answer")
    async def answer(pack: str, slug: str, req: AnswerRequest, request: Request) -> dict:
        lesson = lesson_or_404(f"{pack}/{slug}")
        out = await _answer(lesson, req)
        if out.get("correct") and lesson.kind in ("experiment", "incident"):
            drills.record(lesson.id, request.state.user.display_name, req.question)
        return out

    @app.get("/api/admin/gameday")
    async def gameday() -> dict:
        act = drills.current
        lesson_id = act.lesson if act else None
        lesson = registry.lesson(lesson_id) if lesson_id else None
        questions = [{"id": q.get("id", f"q{i}"), "prompt": q.get("prompt", "")} for i, q in enumerate(((lesson.meta.get("quiz") or {}).get("questions", [])) if lesson else [])]
        return {"activity": act.public(reveal=True) if act else None, "questions": questions, "board": drills.board(lesson_id) if lesson_id else {}}

    async def _answer(lesson, req: AnswerRequest) -> dict:
        questions = (lesson.meta.get("quiz") or {}).get("questions", [])
        for i, q in enumerate(questions):
            if q.get("id", f"q{i}") == req.question and q.get("kind") == "time":
                act = drills.last.get(lesson.id)
                if not act or act.fault_started is None:
                    return {"correct": False, "explanation": "Start the incident and let it run first."}
                try:
                    picked = float(req.answer if isinstance(req.answer, str) else req.answer[0]) / 1000
                except (TypeError, ValueError, IndexError):
                    return {"correct": False, "explanation": "Enter a time."}
                off = picked - act.fault_started
                tol = float(q.get("tolerance_s", 60))
                if abs(off) <= tol:
                    return {"correct": True, "explanation": q.get("explanation", f"It started at {time.strftime('%H:%M:%S', time.localtime(act.fault_started))}.")}
                return {"correct": False, "explanation": f"Too {'late' if off > 0 else 'early'}. " + q.get("hint", "Look for where the line first leaves its usual band.")}
            if q.get("id", f"q{i}") == req.question and q.get("kind") == "ratio":
                # Graded against this run's own samples: mean over one window divided by mean over another.
                act = drills.last.get(lesson.id)
                if not act or act.status == "running":
                    return {"correct": False, "explanation": "Run the experiment to the end first."}

                def mean(w: list) -> float | None:
                    vals = [v for t, v in act.samples if act.started + w[0] <= t / 1000 <= act.started + w[1]]
                    return sum(vals) / len(vals) if vals else None
                num, den = mean(q["numerator"]), mean(q["denominator"])
                if num is None or not den:
                    return {"correct": False, "explanation": "This run has no samples in the windows the question compares. Run it again."}
                ratio = num / den
                picked = str(req.answer if isinstance(req.answer, str) else req.answer[0])
                right = next((o for o in q["options"] if float(o.get("min", float("-inf"))) <= ratio < float(o.get("max", float("inf")))), None)
                ok = right is not None and right["id"] == picked
                measured = f"This run measured {ratio:.2f}× ({num:.4g} vs {den:.4g})."
                return {"correct": ok, "explanation": (q.get("explanation", "") + " " + measured).strip() if ok else measured + " " + q.get("hint", "Read the chart again.")}
            if q.get("id", f"q{i}") == req.question and q.get("kind") == "outcome":
                act = drills.last.get(lesson.id)
                if not act or act.status == "running":
                    return {"correct": False, "explanation": "Run the experiment to the end first."}
                actual = "aborted" if act.status == "aborted" else "held" if act.hypothesis_held else "rejected"
                if act.status == "stopped":
                    return {"correct": False, "explanation": "The run was stopped early. Run it again to the end."}
                ok = str(req.answer if isinstance(req.answer, str) else req.answer[0]) == actual
                return {"correct": ok, "explanation": q.get("explanation", "") if ok else "Look at the chart again: compare the line to the limit during the fault window."}
            if q.get("id", f"q{i}") == req.question and q.get("kind") == "query":
                b = backend_or_404(q.get("backend", "victoriametrics"))
                learner_q = req.answer if isinstance(req.answer, str) else " ".join(req.answer)
                at_ms = int(time.time() * 1000)
                res = await b.adapter.query(q.get("language", "metricsql"), learner_q, at_ms=at_ms, range_s=900)
                if res is None or res.error:
                    return {"correct": False, "explanation": f"The query failed: {res.error if res else 'unsupported'}"}
                check = {"id": q.get("id"), "type": "query", "title": q.get("prompt", "")} | {k: q[k] for k in ("reference", "alternatives", "must_include", "must_match", "mistakes", "expect", "tolerance", "value_columns", "ignore_columns", "hint") if k in q}
                graded = await grade_query(check, b, QueryRequest(backend=b.id, language=q.get("language", "metricsql"), query=learner_q), res, at_ms)
                ok = graded["status"] == checks.PASS
                return {"correct": ok, "explanation": q.get("explanation", "That query shows it.") if ok else graded["detail"]}
            if q.get("id", f"q{i}") == req.question:
                expected = q["answer"]
                if isinstance(expected, list):
                    correct = sorted(map(str, expected)) == sorted(map(str, req.answer if isinstance(req.answer, list) else [req.answer]))
                else:
                    accepted = [expected] + list(q.get("accept", []))
                    correct = any(free_text_matches(req.answer, a) for a in accepted)
                return {"correct": correct, "explanation": q.get("explanation", "") if correct else q.get("hint", "Not quite. Look again.")}
        raise HTTPException(404, "Unknown question")

    @app.post("/api/lessons/{pack}/{slug}/verify")
    async def verify(pack: str, slug: str) -> dict:
        lesson = lesson_or_404(f"{pack}/{slug}")
        out = []
        for c in lesson.checks():
            if c["type"] != "backend":
                continue
            b = registry.backends.get(c.get("backend", ""))
            if not b or not b.enabled or not b.adapter:
                out.append(checks.result(c, checks.FAIL, f"The `{c.get('backend')}` backend isn't enabled."))
                continue
            try:
                v = await b.adapter.verify(c, {"lesson": lesson.id})
            except Exception as e:
                v = None
                out.append(checks.result(c, checks.FAIL, f"Could not verify: {type(e).__name__}"))
                continue
            if v is None:
                out.append(checks.result(c, checks.FAIL, f"{b.title} can't verify `{c.get('verify')}`."))
            else:
                out.append(checks.result(c, checks.PASS if v.passed else checks.FAIL, v.detail))
        return {"checks": out}

    # ------------------------------------------------------------ scenario
    def scenario_or_404():
        s = registry.scenario()
        if not s:
            raise HTTPException(404, "No scenario enabled")
        return s

    @app.get("/api/scenario")
    async def scenario_state() -> dict:
        s = scenario_or_404()

        async def one(svc: dict) -> dict:
            try:
                r = await http.get(svc["url"].rstrip("/") + "/_stats", timeout=1.5)
                return {k: v for k, v in svc.items() if k != "url"} | {"online": r.status_code == 200, "stats": r.json() if r.status_code == 200 else None}
            except (httpx.HTTPError, ValueError):
                return {k: v for k, v in svc.items() if k != "url"} | {"online": False, "stats": None}

        services = await asyncio.gather(*(one(svc) for svc in s.services()))
        for svc in services:
            if svc["id"] in scenario_changes:
                svc["changed"] = scenario_changes[svc["id"]]
        return s.public() | {"services": services}

    @app.post("/api/scenario/services/{service_id}/chaos")
    async def set_chaos(service_id: str, req: ChaosRequest, ttl_s: float | None = None) -> dict:
        s = scenario_or_404()
        svc = next((x for x in s.services() if x["id"] == service_id), None)
        if not svc:
            raise HTTPException(404, "Unknown service")
        try:
            r = await http.post(svc["url"].rstrip("/") + "/_chaos", json=req.model_dump(exclude_none=True))
            if r.status_code != 200:
                raise HTTPException(502, f"{service_id} rejected the change (HTTP {r.status_code}).")
            state = r.json()
            user = auth.current_user.get()
            active = bool(state.get("active", state.get("latency_ms") or state.get("error_rate")))
            if active:
                scenario_changes[service_id] = {"by": user.display_name if user else "lab", "at": time.time(), "expires": time.time() + ttl_s if ttl_s else None}
            else:
                scenario_changes.pop(service_id, None)
            return state
        except httpx.HTTPError as e:
            raise HTTPException(502, f"{service_id} is unreachable: {type(e).__name__}")

    @app.post("/api/scenario/load")
    async def set_load(req: LoadRequest) -> dict:
        s = scenario_or_404()
        gen = next((x for x in s.services() if x["role"] == "loadgen"), None)
        if not gen:
            raise HTTPException(404, "Scenario has no load generator")
        try:
            r = await http.post(gen["url"].rstrip("/") + "/_load", json={"rps": max(0.0, min(req.rps, 50.0))})
            return r.json()
        except httpx.HTTPError as e:
            raise HTTPException(502, f"Load generator unreachable: {type(e).__name__}")

    async def expire_faults() -> None:
        """Clear faults that lessons injected once their time is up, so a shared lab heals itself."""
        while True:
            await asyncio.sleep(10)
            now = time.time()
            for service_id, change in list(scenario_changes.items()):
                if change.get("expires") and change["expires"] < now:
                    try:
                        await set_chaos(service_id, ChaosRequest(reset=True))
                        log.info("fault on %s expired", service_id)
                    except HTTPException:
                        scenario_changes.pop(service_id, None)

    @app.on_event("startup")
    async def _start_expiry() -> None:
        if registry.scenario():
            asyncio.create_task(expire_faults())

    @app.post("/api/scenario/reset")
    async def reset_scenario() -> dict:
        s = scenario_or_404()
        scenario_changes.clear()
        # Every service, the load generator included: in the pipeline, `orders` is
        # both the load generator and a fault target (routing key, transient, HA policy).
        for svc in s.services():
            try:
                await http.post(svc["url"].rstrip("/") + "/_chaos", json={"reset": True})
            except httpx.HTTPError as e:
                log.warning("could not reset %s: %s", svc["id"], e)
        return {"ok": True}

    # ------------------------------------------------------------ experiments & incidents
    async def _apply(faults: dict[str, dict]) -> None:
        for service_id, settings_ in faults.items():
            try:
                await set_chaos(service_id, ChaosRequest(**settings_))
            except HTTPException as e:
                log.warning("could not apply fault to %s: %s", service_id, e.detail)

    async def _load(rps: float) -> None:
        try:
            await set_load(LoadRequest(rps=rps))
        except HTTPException:
            pass

    async def _reset() -> None:
        try:
            await reset_scenario()
            await _load(40)
        except HTTPException:
            pass

    async def _query(backend_id: str, language: str, q: str) -> float | None:
        b = registry.backends.get(backend_id)
        if not b or not b.enabled or not b.adapter:
            return None
        try:
            return scalar(await b.adapter.query(language, q, range_s=60))
        except Exception:
            return None

    drills = Drills(_apply, _load, _reset, _query)
    app.state.drills = drills

    @app.get("/api/activity")
    async def activity(lesson: str | None = None) -> dict:
        last = drills.last.get(lesson) if lesson else None
        return {"current": drills.state(), "last": last.public() if last and last is not drills.current else None}

    @app.post("/api/lessons/{pack}/{slug}/start")
    async def start_activity(pack: str, slug: str, request: Request) -> dict:
        lesson = lesson_or_404(f"{pack}/{slug}")
        if lesson.kind not in ("experiment", "incident"):
            raise HTTPException(400, "This lesson has nothing to start.")
        user = request.state.user
        if settings.scenario_control == "admins" and user.role != "admin":
            raise HTTPException(403, "On this deployment, only admins start experiments and incidents.")
        if not registry.scenario():
            raise HTTPException(400, "No scenario is enabled.")
        try:
            act = drills.start(lesson.kind, lesson.id, lesson.meta.get("title", lesson.id), user.display_name, lesson.meta.get(lesson.kind) or {})
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return act.public()

    @app.post("/api/activity/stop")
    async def stop_activity(request: Request) -> dict:
        user = request.state.user
        cur = drills.current
        if cur and cur.status == "running" and cur.by != user.display_name and user.role != "admin":
            raise HTTPException(403, f"Only {cur.by} or an admin can stop this.")
        await drills.stop(f"Stopped by {user.display_name}")
        return {"ok": True}

    @app.post("/api/lessons/{pack}/{slug}/setup")
    async def setup_lesson(pack: str, slug: str) -> dict:
        """Apply the scenario state a lesson needs (e.g. inject a fault to investigate)."""
        lesson = lesson_or_404(f"{pack}/{slug}")
        spec = lesson.meta.get("scenario") or {}
        s = registry.scenario()
        if not s or not spec:
            return {"applied": []}
        applied = []
        if spec.get("reset", True):
            await reset_scenario()
        for service_id, chaos in (spec.get("chaos") or {}).items():
            try:
                await set_chaos(service_id, ChaosRequest(**chaos), ttl_s=settings.fault_ttl_s)
                applied.append(service_id)
            except HTTPException:
                pass
        if "load" in spec:
            try:
                await set_load(LoadRequest(rps=spec["load"]))
            except HTTPException:
                pass
        return {"applied": applied}

    # ------------------------------------------------------------ workspaces and the console (task lessons)
    def ws_lesson(pack: str, slug: str):
        lesson = lesson_or_404(f"{pack}/{slug}")
        if lesson.kind not in ("task", "config", "incident", "experiment"):
            raise HTTPException(400, "This lesson has no workspace.")
        return lesson

    @app.post("/api/lessons/{pack}/{slug}/workspace")
    async def workspace_open(pack: str, slug: str, request: Request, reset: bool = False) -> dict:
        lesson = ws_lesson(pack, slug)
        ws = await workspaces.ensure(request.state.user.id, lesson, reset=reset)
        return ws.public() | {"management_url": settings.public_mgmt_url}

    @app.get("/api/lessons/{pack}/{slug}/workspace")
    async def workspace_state(pack: str, slug: str, request: Request) -> dict:
        lesson = ws_lesson(pack, slug)
        ws = workspaces.get(request.state.user.id, lesson.id)
        if not ws:
            return {"ready": False}
        out = ws.public() | {"management_url": settings.public_mgmt_url}
        if ws.vhost and ws.ready:
            try:
                out["live"] = await broker.snapshot(ws.vhost)
            except Exception:
                pass
        return out

    @app.post("/api/lessons/{pack}/{slug}/console")
    async def console(pack: str, slug: str, req: ConsoleRequest, request: Request) -> dict:
        lesson = ws_lesson(pack, slug)
        ws = await workspaces.ensure(request.state.user.id, lesson)
        if not ws.ready:
            raise HTTPException(409, ws.error or "The workspace isn't ready yet.")
        return await workspaces.run_line(ws, req.line, req.node, lesson)

    @app.post("/api/lessons/{pack}/{slug}/check")
    async def workspace_check(pack: str, slug: str, request: Request) -> dict:
        """Grade a task: read the workspace (vhost, nodes, console history) and run the checks."""
        lesson = ws_lesson(pack, slug)
        ws = await workspaces.ensure(request.state.user.id, lesson)
        data = await workspaces.snapshot(ws, lesson)
        lesson_checks = [c for c in lesson.checks() if c["type"] not in checks.DEFERRED]
        results = checks.evaluate(lesson_checks, data, {"collecting": False, "output": [], "exit_code": 0})
        try:
            if all(r["status"] == checks.PASS for r in results):
                await db.save_run(request.state.user.id, {"id": f"task-{int(time.time())}", "lesson": lesson.id, "status": "done", "exit_code": 0, "checks": results, "code": "\n".join(h["line"] for h in ws.history)})
        except Exception:
            log.exception("could not save task result")
        return {"checks": results}

    @app.delete("/api/lessons/{pack}/{slug}/workspace")
    async def workspace_delete(pack: str, slug: str, request: Request) -> dict:
        lesson = ws_lesson(pack, slug)
        ws = workspaces.get(request.state.user.id, lesson.id)
        if ws:
            await workspaces.delete(ws)
        return {"ok": True}

    # ------------------------------------------------------------ broker inspector (shared cluster)
    @app.get("/api/cluster")
    async def cluster_state() -> dict:
        nodes = await broker.nodes()
        overview = await broker.get("/overview") or {}
        return {"nodes": nodes, "cluster_name": overview.get("cluster_name"), "version": overview.get("rabbitmq_version"), "erlang": overview.get("erlang_version"),
                "totals": overview.get("queue_totals", {}), "rates": {k: (v or {}).get("rate") for k, v in (overview.get("message_stats") or {}).items() if k.endswith("_details")},
                "object_totals": overview.get("object_totals", {})}

    @app.get("/api/vhosts/{vhost}/snapshot")
    async def vhost_snapshot(vhost: str) -> dict:
        if not (vhost.startswith(("run-", "ws-")) or vhost in ("pipeline",)):
            raise HTTPException(403, "Only lab vhosts can be inspected here.")
        return await broker.snapshot(vhost)

    # ------------------------------------------------------------ static UI
    @app.get("/healthz")
    async def healthz() -> dict:
        return {"ok": True}

    static = settings.static_dir
    if (static / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}")
        async def spa(path: str):
            if path.startswith(("api/", "tap/")):
                raise HTTPException(404)
            candidate = static / path
            if path and candidate.is_file() and static in candidate.resolve().parents:
                return FileResponse(candidate)
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app
