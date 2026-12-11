from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    port: int = field(default_factory=lambda: int(os.getenv("RABBIT_LAB_PORT", "8000")))
    plugins_dir: Path = field(default_factory=lambda: Path(os.getenv("RABBIT_LAB_PLUGINS_DIR", str(ROOT / "plugins"))))
    static_dir: Path = field(default_factory=lambda: Path(os.getenv("RABBIT_LAB_STATIC_DIR", str(ROOT / "web" / "dist"))))
    backends: list[str] = field(default_factory=lambda: _list("RABBIT_LAB_BACKENDS", "victoriametrics"))
    lesson_packs: list[str] = field(default_factory=lambda: _list("RABBIT_LAB_LESSON_PACKS"))
    scenarios: list[str] = field(default_factory=lambda: _list("RABBIT_LAB_SCENARIOS", "pipeline"))
    runner_url: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_RUNNER_URL", ""))
    run_timeout: float = field(default_factory=lambda: float(os.getenv("RABBIT_LAB_RUN_TIMEOUT", "30")))
    runs_enabled: bool = field(default_factory=lambda: _bool("RABBIT_LAB_RUNS_ENABLED", True))
    reload: bool = field(default_factory=lambda: _bool("RABBIT_LAB_RELOAD", False))  # re-read lesson packs on change (for authors)

    # The broker. The lab talks to the management API; learner code gets AMQP URLs.
    mgmt_url: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_MGMT_URL", "http://localhost:15672"))
    mgmt_user: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_MGMT_USER", "guest"))
    mgmt_password: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_MGMT_PASSWORD", "guest"))
    # Host the lab itself uses for AMQP (event stream, bulk publishing).
    amqp_host: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_AMQP_HOST", "localhost"))
    amqp_port: int = field(default_factory=lambda: int(os.getenv("RABBIT_LAB_AMQP_PORT", "5672")))
    # Host and node list as learner code sees them (inside the runner network).
    runner_amqp_host: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_RUNNER_AMQP_HOST", "rmq1"))
    nodes: list[str] = field(default_factory=lambda: _list("RABBIT_LAB_NODES", "rmq1,rmq2,rmq3"))
    # Where learner consumers reach the ledger (the lab), as seen from the runner.
    ledger_base: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_LEDGER_BASE", "http://127.0.0.1:8000"))
    # The controller: node faults, CLI execution in nodes, sandboxes, PerfTest.
    controller_url: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_CONTROLLER_URL", ""))
    # Links shown to the learner (their browser, not the lab's network).
    public_mgmt_url: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_PUBLIC_MGMT_URL", "http://localhost:15672"))
    grafana_url: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_GRAFANA_URL", "http://localhost:3000"))

    # Persistence and accounts
    database_url: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_DATABASE_URL", ""))
    auth: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_AUTH", "open"))  # open | accounts
    signup: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_SIGNUP", "open"))  # open | closed (admins create users)
    admin_username: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_ADMIN_USERNAME", ""))
    admin_password: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_ADMIN_PASSWORD", ""))
    cookie_secure: bool = field(default_factory=lambda: _bool("RABBIT_LAB_COOKIE_SECURE", False))
    # Who may change the shared scenario (faults, traffic): everyone | admins
    scenario_control: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_SCENARIO_CONTROL", "everyone"))
    # Faults a lesson injects are cleared automatically after this long.
    fault_ttl_s: int = field(default_factory=lambda: int(os.getenv("RABBIT_LAB_FAULT_TTL", "900")))
    environment: str = field(default_factory=lambda: os.getenv("RABBIT_LAB_ENVIRONMENT", "lab"))
