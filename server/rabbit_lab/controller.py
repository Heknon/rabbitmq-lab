"""The controller: the only part of the lab that can touch the cluster's machines.

It holds the Docker socket, so it runs as its own service and exposes a small,
fixed set of operations:

* node operations: stop, start, kill, restart, disconnect from / reconnect to the network
* rabbitmqctl, rabbitmq-diagnostics, rabbitmq-plugins, rabbitmq-queues,
  rabbitmq-upgrade and rabbitmqadmin inside a node (argv only, never a shell)
* broker-level faults: a low memory watermark, a high disk limit, a short consumer timeout
* PerfTest runs against the cluster
* sandboxes: throwaway clusters a learner may break (join, reset, upgrade, configure)

It also acts as the ``cluster`` service of the pipeline scenario (``/_stats``, ``/_chaos``).
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import shlex
import tarfile
import time
from typing import Any

import httpx

log = logging.getLogger("rabbit_lab.controller")

TOOLS = {"rabbitmqctl", "rabbitmq-diagnostics", "rabbitmq-plugins", "rabbitmq-queues", "rabbitmq-upgrade", "rabbitmqadmin", "rabbitmq-streams"}
NODE_OPS = {"stop", "start", "kill", "restart", "disconnect", "connect", "pause", "unpause", "upgrade"}
COOKIE = os.getenv("RABBIT_LAB_ERLANG_COOKIE", "rabbitmq-lab-cookie")
MAX_OUTPUT = 60_000


class ControllerClient:
    """What the lab uses to talk to the controller service."""

    def __init__(self, url: str, http: httpx.AsyncClient):
        self.url = url.rstrip("/")
        self.http = http

    async def exec(self, node: str, argv: list[str], sandbox: str | None = None, timeout: float = 30) -> dict:
        r = await self.http.post(f"{self.url}/exec", json={"node": node, "argv": argv, "sandbox": sandbox, "timeout": timeout}, timeout=timeout + 5)
        r.raise_for_status()
        return r.json()

    async def node_action(self, op: str, node: str, sandbox: str | None = None) -> dict:
        r = await self.http.post(f"{self.url}/node", json={"op": op, "node": node, "sandbox": sandbox}, timeout=90)
        r.raise_for_status()
        return r.json()

    async def stats(self) -> dict:
        r = await self.http.get(f"{self.url}/_stats", timeout=5)
        r.raise_for_status()
        return r.json()

    async def sandbox_logs(self, sid: str, node: str = "sbx1", tail: int = 60) -> dict:
        r = await self.http.get(f"{self.url}/sandbox/{sid}/logs", params={"node": node, "tail": tail}, timeout=20)
        r.raise_for_status()
        return r.json()

    async def sandbox(self, method: str, sid: str, body: dict | None = None) -> dict:
        r = await self.http.request(method, f"{self.url}/sandbox/{sid}", json=body, timeout=180)
        if r.status_code >= 400:
            raise RuntimeError(r.json().get("detail", f"HTTP {r.status_code}"))
        return r.json()

    async def sandboxes(self) -> list[dict]:
        r = await self.http.get(f"{self.url}/sandboxes", timeout=20)
        r.raise_for_status()
        return r.json()

    async def perf_test(self, args: list[str], seconds: int) -> dict:
        r = await self.http.post(f"{self.url}/perf-test", json={"args": args, "seconds": seconds}, timeout=seconds + 60)
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------- the service

from pydantic import BaseModel  # noqa: E402


class ExecRequest(BaseModel):
    node: str = "rmq1"
    argv: list[str]
    sandbox: str | None = None
    timeout: float = 30

class NodeRequest(BaseModel):
    op: str
    node: str
    sandbox: str | None = None
    image: str | None = None

class PerfRequest(BaseModel):
    args: list[str]
    seconds: int = 20

class SandboxRequest(BaseModel):
    nodes: int = 1
    image: str = "rabbitmq:3.13-management"
    images: list[str] | None = None  # per node, for mixed-version clusters
    config: str = ""
    advanced: str | None = None
    enabled_plugins: str = "[rabbitmq_management,rabbitmq_prometheus]."
    cluster: bool = True  # peer discovery between the sandbox nodes




def create_controller_app():
    import docker
    from fastapi import FastAPI, HTTPException

    client = docker.from_env()
    project = os.getenv("RABBIT_LAB_PROJECT", "rabbitmq-lab")
    perf_image = os.getenv("RABBIT_LAB_PERFTEST_IMAGE", "pivotalrabbitmq/perf-test:latest")
    app = FastAPI(title="RabbitMQ Lab controller")
    faults: dict[str, Any] = {}
    detached: dict[str, list[tuple[str, list[str]]]] = {}  # container name -> [(network, aliases)]

    def container(node: str, sandbox: str | None = None):
        labels = [f"rabbitmq-lab.node={node}"]
        labels.append(f"rabbitmq-lab.sandbox={sandbox}" if sandbox else f"rabbitmq-lab.project={project}")
        found = client.containers.list(all=True, filters={"label": labels})
        if not found:
            raise HTTPException(404, f"No node `{node}`" + (f" in sandbox {sandbox}" if sandbox else ""))
        return found[0]

    def nodes(sandbox: str | None = None) -> list:
        label = f"rabbitmq-lab.sandbox={sandbox}" if sandbox else f"rabbitmq-lab.project={project}"
        cs = client.containers.list(all=True, filters={"label": [label, "rabbitmq-lab.node"]})
        return sorted(cs, key=lambda c: c.labels.get("rabbitmq-lab.node", ""))

    def run_exec(c, argv: list[str], timeout: float = 30) -> dict:
        if c.status != "running":
            return {"code": 1, "output": f"{c.labels.get('rabbitmq-lab.node')} is not running (container {c.status}).", "duration_ms": 0}
        started = time.monotonic()
        # `timeout` inside the container keeps a hung rabbitmqctl from hanging the lab.
        res = c.exec_run(["timeout", str(int(timeout)), *argv], demux=False, environment={"RABBITMQ_CTL_ERL_ARGS": f"-setcookie {COOKIE}"})
        out = (res.output or b"").decode("utf-8", "replace")
        if res.exit_code == 124:
            out += f"\n(timed out after {int(timeout)} s)"
        return {"code": res.exit_code, "output": out[-MAX_OUTPUT:], "duration_ms": round((time.monotonic() - started) * 1000)}

    def ctl(node: str, *args: str, sandbox: str | None = None) -> dict:
        return run_exec(container(node, sandbox), ["rabbitmqctl", *args])


    @app.get("/healthz")
    def healthz() -> dict:
        client.ping()
        return {"ok": True}

    @app.post("/exec")
    def exec_(req: ExecRequest) -> dict:
        if not req.argv or req.argv[0] not in TOOLS:
            raise HTTPException(400, f"Only {', '.join(sorted(TOOLS))} can run on a node.")
        return run_exec(container(req.node, req.sandbox), req.argv, min(req.timeout, 120))


    def upgrade_node(c, node: str, sandbox: str, image: str):
        """Replace a sandbox node's container with another image, keeping its data
        volume, its config files and its cookie: what a package upgrade does on a VM."""
        if not re.fullmatch(r"rabbitmq:3\.\d+(\.\d+)?-management", image):
            raise HTTPException(400, "Use an official image like rabbitmq:3.13-management.")
        c.reload()
        cfg, _ = c.get_archive("/etc/rabbitmq")
        cfg = b"".join(cfg)
        env = {k: v for k, v in (e.split("=", 1) for e in c.attrs["Config"]["Env"]) if k.startswith("RABBITMQ_")}
        labels = dict(c.attrs["Config"]["Labels"])
        name, net = c.name, f"rmqlab-sbx-{sandbox}"
        mounts = {m["Name"]: {"bind": m["Destination"], "mode": "rw"} for m in c.attrs.get("Mounts", []) if m.get("Type") == "volume"}
        if not mounts:
            raise HTTPException(409, "This sandbox node has no data volume; reset the sandbox and try again.")
        try:
            c.stop(timeout=60)
        except Exception:
            pass
        c.remove(force=True)
        new = client.containers.create(image, name=name, hostname=node, network=net, mem_limit="768m",
                                       environment=env, labels=labels, volumes=mounts)
        new.put_archive("/etc", cfg)
        new.start()
        return new

    def node_op(op: str, node: str, sandbox: str | None = None, image: str | None = None) -> dict:
        if op not in NODE_OPS:
            raise HTTPException(400, f"Unknown operation {op}")
        c = container(node, sandbox)
        if op == "upgrade":
            if not sandbox or not image:
                raise HTTPException(400, "upgrade needs a sandbox node and an image")
            c = upgrade_node(c, node, sandbox, image)
            return {"node": node, "op": op, "container": c.status, "image": image}
        if op == "stop":
            c.stop(timeout=60)
        elif op == "start":
            c.start()
        elif op == "kill":
            c.kill()
        elif op == "restart":
            c.restart(timeout=60)
        elif op == "pause":
            c.pause()
        elif op == "unpause":
            c.unpause()
        elif op == "disconnect":
            c.reload()
            nets = c.attrs["NetworkSettings"]["Networks"]
            saved = []
            for name, info in nets.items():
                saved.append((name, info.get("Aliases") or [node]))
                client.networks.get(name).disconnect(c)
            detached[c.name] = saved
        elif op == "connect":
            for name, aliases in detached.pop(c.name, []):
                client.networks.get(name).connect(c, aliases=[a for a in aliases if a != c.id[:12]])
        c.reload()
        if sandbox is None:
            if op in ("stop", "kill", "disconnect", "pause"):
                faults[f"node_{op}"] = node
            else:
                for k in ("node_stop", "node_kill", "node_disconnect", "node_pause"):
                    if faults.get(k) == node:
                        faults.pop(k)
        return {"node": node, "op": op, "container": c.status}

    @app.post("/node")
    def node(req: NodeRequest) -> dict:
        return node_op(req.op, req.node, req.sandbox)

    @app.get("/_stats")
    def stats() -> dict:
        out = []
        for c in nodes():
            n = c.labels["rabbitmq-lab.node"]
            out.append({"node": n, "container": c.status, "detached": c.name in detached})
        return {"nodes": out, "faults": faults, "active": bool(faults)}

    @app.post("/_chaos")
    def chaos(body: dict) -> dict:
        """Cluster faults for experiments and incidents. ``reset`` heals everything."""
        if body.get("reset"):
            heal()
            return stats()
        for op in ("stop", "kill", "disconnect", "pause", "restart", "start", "connect"):
            if body.get(f"node_{op}"):
                node_op(op, body[f"node_{op}"])
        if "memory_watermark" in body:
            spec = body["memory_watermark"]
            for n in [spec.get("node", "rmq1")]:
                ctl(n, "set_vm_memory_high_watermark", "absolute", str(spec.get("value", "50MB")))
            faults["memory_watermark"] = spec
        if "disk_limit" in body:
            spec = body["disk_limit"]
            ctl(spec.get("node", "rmq1"), "set_disk_free_limit", str(spec.get("value", "1000GB")))
            faults["disk_limit"] = spec
        if "policy" in body:
            spec = body["policy"]
            ctl(spec.get("node", "rmq1"), "set_policy", "-p", spec.get("vhost", "/"), "--apply-to", spec.get("apply_to", "queues"),
                "--priority", str(spec.get("priority", 0)), spec["name"], spec["pattern"], json.dumps(spec["definition"]))
            faults.setdefault("policies", []).append([spec.get("vhost", "/"), spec["name"]])
        if "perf_test" in body:
            spec = body["perf_test"]
            for c in client.containers.list(all=True, filters={"label": "rabbitmq-lab.perf"}):
                c.remove(force=True)
            ref = nodes()[0]
            ref.reload()
            network = next(iter(ref.attrs["NetworkSettings"]["Networks"]))
            args = [a for a in spec.get("args", []) if a not in ("-z", "--time")]
            client.containers.run(perf_image, [*args, "-z", str(max(5, min(int(spec.get("seconds", 60)), 900)))], network=network, detach=True,
                                  mem_limit="768m", labels={"rabbitmq-lab.perf": "1", "rabbitmq-lab.project": project})
            faults["perf_test"] = spec
        if "many_queues" in body:
            # Thousands of idle queues in a throwaway vhost, declared in one call on rmq1.
            n = max(1, min(int(body["many_queues"].get("count", 5000)), 20000))
            ctl("rmq1", "add_vhost", "lab-many")
            run_exec(container("rmq1"), ["rabbitmqctl", "eval",
                f'[rabbit_amqqueue:declare(rabbit_misc:r(<<"lab-many">>, queue, list_to_binary("q." ++ integer_to_list(N))), true, false, [], none, <<"lab">>) || N <- lists:seq(1, {n})], ok.'], 300)
            faults["many_queues"] = n
        if "consumer_timeout_ms" in body:
            for c in nodes():
                run_exec(c, ["rabbitmqctl", "eval", f"application:set_env(rabbit, consumer_timeout, {int(body['consumer_timeout_ms'])})."])
            faults["consumer_timeout_ms"] = body["consumer_timeout_ms"]
            # A channel reads consumer_timeout when it opens, so the change reaches
            # only new channels: close the pipeline's connections, as the rolling
            # restart that ships such a config change would, and let them reconnect.
            ctl("rmq1", "close_all_connections", "-p", "pipeline", "config change")
        return stats()

    def heal() -> None:
        for c in nodes():
            n = c.labels["rabbitmq-lab.node"]
            try:
                if c.status == "paused":
                    c.unpause()
                if c.name in detached:
                    node_op("connect", n)
                c.reload()
                if c.status != "running":
                    c.start()
            except Exception as e:
                log.warning("heal %s: %s", n, e)
        for c in nodes():
            n = c.labels["rabbitmq-lab.node"]
            if "memory_watermark" in faults:
                run_exec(c, ["rabbitmqctl", "set_vm_memory_high_watermark", "0.6"])
            if "disk_limit" in faults:
                run_exec(c, ["rabbitmqctl", "set_disk_free_limit", "1GB"])
            if "consumer_timeout_ms" in faults:
                run_exec(c, ["rabbitmqctl", "eval", "application:set_env(rabbit, consumer_timeout, 1800000)."])
        for c in client.containers.list(all=True, filters={"label": "rabbitmq-lab.perf"}):
            try:
                c.remove(force=True)
            except Exception:
                pass
        if "perf_test" in faults:  # queues PerfTest left behind (no consumer ever attached, so no auto-delete)
            r = ctl("rmq1", "list_queues", "-p", "/", "name", "--no-table-headers", "-q")
            for qn in r.get("output", "").split():
                if qn.startswith("perf."):
                    ctl("rmq1", "delete_queue", "-p", "/", qn)
        if "many_queues" in faults:
            run_exec(container("rmq1"), ["rabbitmqctl", "delete_vhost", "lab-many"], 300)
        for vhost, name in faults.get("policies", []):
            try:
                ctl("rmq1", "clear_policy", "-p", vhost, name)
            except Exception:
                pass
        faults.clear()

    # ------------------------------------------------------------ PerfTest

    @app.post("/perf-test")
    def perf(req: PerfRequest) -> dict:
        seconds = max(5, min(req.seconds, 120))
        ref = nodes()[0]
        ref.reload()
        network = next(iter(ref.attrs["NetworkSettings"]["Networks"]))
        args = [a for a in req.args if a not in ("-z", "--time")]
        started = time.monotonic()
        out = client.containers.run(perf_image, [*args, "-z", str(seconds)], network=network, remove=True, stdout=True, stderr=True, mem_limit="512m")
        return {"output": out.decode("utf-8", "replace")[-MAX_OUTPUT:], "duration_ms": round((time.monotonic() - started) * 1000)}

    # ------------------------------------------------------------ sandboxes

    def put_file(c, path: str, text: str) -> None:
        data = text.encode()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            info = tarfile.TarInfo(os.path.basename(path))
            info.size, info.mode, info.uid, info.gid = len(data), 0o644, 999, 999
            tar.addfile(info, io.BytesIO(data))
        buf.seek(0)
        c.put_archive(os.path.dirname(path), buf.getvalue())

    def sandbox_state(sid: str) -> dict:
        cs = nodes(sid)
        return {"id": sid, "nodes": [{"node": c.labels["rabbitmq-lab.node"], "container": c.status, "image": c.image.tags[0] if c.image.tags else c.image.short_id} for c in cs]}

    @app.get("/sandboxes")
    def list_sandboxes() -> list[dict]:
        """Every sandbox cluster that exists, with when its first node was created."""
        out: dict[str, str] = {}
        for c in client.containers.list(all=True, filters={"label": "rabbitmq-lab.sandbox"}):
            sid = c.labels.get("rabbitmq-lab.sandbox", "")
            created = c.attrs.get("Created", "")
            if sid and (sid not in out or created < out[sid]):
                out[sid] = created
        return [{"sid": k, "created": v} for k, v in out.items()]

    @app.get("/sandbox/{sid}")
    def get_sandbox(sid: str) -> dict:
        return sandbox_state(sid)

    @app.post("/sandbox/{sid}")
    def create_sandbox(sid: str, req: SandboxRequest) -> dict:
        delete_sandbox(sid)
        net_name = f"rmqlab-sbx-{sid}"
        net = client.networks.create(net_name, labels={"rabbitmq-lab.sandbox": sid})
        names = [f"sbx{k + 1}" for k in range(max(1, min(req.nodes, 4)))]
        peer = ""
        if req.cluster and len(names) > 1:
            peer = "cluster_formation.peer_discovery_backend = classic_config\n" + "".join(f"cluster_formation.classic_config.nodes.{i + 1} = rabbit@{n}\n" for i, n in enumerate(names))
        base = "loopback_users = none\n"
        for i, n in enumerate(names):
            image = (req.images or [])[i] if req.images and i < len(req.images) else req.image
            c = client.containers.create(
                image, name=f"{net_name}-{n}", hostname=n, network=net_name, mem_limit="768m",
                environment={"RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS": f"-setcookie {COOKIE}", "RABBITMQ_CTL_ERL_ARGS": f"-setcookie {COOKIE}"},
                labels={"rabbitmq-lab.sandbox": sid, "rabbitmq-lab.node": n},
                # A named data volume, so `lab upgrade` can swap the image and keep the node's data.
                volumes={client.volumes.create(f"{net_name}-{n}-data", labels={"rabbitmq-lab.sandbox": sid}).name: {"bind": "/var/lib/rabbitmq", "mode": "rw"}},
            )
            put_file(c, "/etc/rabbitmq/rabbitmq.conf", base + peer + (req.config or ""))
            put_file(c, "/etc/rabbitmq/enabled_plugins", req.enabled_plugins)
            if req.advanced:
                put_file(c, "/etc/rabbitmq/advanced.config", req.advanced)
            c.start()
        # The lab's own network can reach sandbox nodes too (management API checks).
        for c in client.containers.list(filters={"label": [f"rabbitmq-lab.project={project}", "rabbitmq-lab.role=lab"]}):
            try:
                net.connect(c)
            except Exception:
                pass
        return sandbox_state(sid)

    @app.delete("/sandbox/{sid}")
    def delete_sandbox(sid: str) -> dict:
        for c in client.containers.list(all=True, filters={"label": f"rabbitmq-lab.sandbox={sid}"}):
            c.remove(force=True)
        for n in client.networks.list(filters={"label": f"rabbitmq-lab.sandbox={sid}"}):
            try:
                n.reload()  # the listed object's container list is stale; the lab's container is still attached
                for c in n.containers:
                    try:
                        n.disconnect(c, force=True)
                    except Exception:
                        pass
                n.remove()
            except Exception as e:
                log.warning("could not remove sandbox network %s: %s", n.name, e)
        for v in client.volumes.list(filters={"label": f"rabbitmq-lab.sandbox={sid}"}):
            try:
                v.remove(force=True)
            except Exception:
                pass
        return {"id": sid, "deleted": True}

    @app.get("/sandbox/{sid}/logs")
    def sandbox_logs(sid: str, node: str = "sbx1", tail: int = 60) -> dict:
        c = container(node, sid)
        return {"node": node, "container": c.status, "logs": c.logs(tail=min(tail, 400)).decode(errors="replace")}

    @app.post("/sandbox/{sid}/node")
    def sandbox_node(sid: str, req: NodeRequest) -> dict:
        return node_op(req.op, req.node, sid, req.image)

    return app


def parse_console(line: str) -> tuple[str, list[str]]:
    """Split a console line into (kind, argv). Kinds: tool, lab, empty."""
    try:
        argv = shlex.split(line)
    except ValueError as e:
        raise ValueError(f"Could not parse that line: {e}")
    if not argv:
        return "empty", []
    if argv[0] == "lab":
        return "lab", argv[1:]
    if argv[0] == "perf-test":
        return "perf", argv[1:]
    if argv[0] in TOOLS:
        return "tool", argv
    raise ValueError(f"`{argv[0]}` isn't available here. The console runs {', '.join(sorted(TOOLS))} on a node, `perf-test`, and `lab stop|start|kill|restart|disconnect|connect <node>`.")


def sync(fn):
    """Run a blocking docker call from async code."""
    async def wrapper(*a, **kw):
        return await asyncio.to_thread(fn, *a, **kw)
    return wrapper
