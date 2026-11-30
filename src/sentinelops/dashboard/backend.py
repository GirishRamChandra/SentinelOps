"""Local dashboard adapters for existing SentinelOps services and frozen artifacts."""

import csv
import hashlib
import io
import json
import os
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

from sentinelops.agents.provider import ModelError, OllamaProvider
from sentinelops.observability.tool_audit import SQLiteToolAudit
from sentinelops.orchestration.workflow import InvestigationWorkflow
from sentinelops.safety.approval import RecoveryApproval, SafetyDenied
from sentinelops.safety.approval_models import ApprovalRequest, Decision, Operator, SessionView
from sentinelops.simulation.runtime import load_snapshot

ROOT = Path(__file__).resolve().parents[3]
MODEL = "qwen2.5-coder:7b"
SCENARIOS = {
    "Cache health alert": "0df2f0960a4462d6bb157228",
    "Gateway routing alert": "330924b46715811eb5a0a361",
    "Authentication monitoring alert": "7bb7ff03e9d5c66c9ffdf1c2",
}
RECORDED_CASES = dict(
    zip(SCENARIOS, ("straightforward", "multi_stage", "insufficient_evidence"), strict=True)
)
SERVICES = {
    "gateway": "API Gateway",
    "auth": "Authentication",
    "backend": "Application",
    "database": "Database",
    "cache": "Cache",
    "worker": "Worker",
    "monitor": "Monitoring",
    "deploy": "Deployment",
}
SENSITIVE_KEYS = {
    "credential",
    "credentials",
    "password",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "access_token",
    "refresh_token",
    "operator_secret",
    "environment_variables",
    "root_cause",
    "expected_recovery",
    "invalid_recovery",
    "success_conditions",
    "split",
}


def read_json(path: Path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def scenario(name: str):
    return load_snapshot((ROOT / "data/runtime" / f"{SCENARIOS[name]}.json").read_bytes())


def safe_data(value):
    if isinstance(value, dict):
        return {
            key: safe_data(item)
            for key, item in value.items()
            if key.casefold().replace("-", "_") not in SENSITIVE_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [safe_data(item) for item in value]
    if isinstance(value, str):
        secret = os.environ.get("SENTINELOPS_OPERATOR_SECRET")
        if secret:
            value = value.replace(secret, "[redacted]")
        return re.sub(
            r"(?i)\b(?:bearer\s+\S+|(?:password|api[_ -]?key|secret|access[_ -]?token)"
            r"\s*[:=]\s*[^\s,;]+)",
            "[redacted]",
            value,
        )
    return value


def as_json(value) -> str:
    return json.dumps(safe_data(value), indent=2, ensure_ascii=False, default=str)


def as_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    rows = safe_data(rows)
    out = io.StringIO()
    fields = list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        cells = {}
        for key, value in row.items():
            text = (
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, (dict, list))
                else ("" if value is None else str(value))
            )
            if text.lstrip().startswith(("=", "+", "-", "@")) or text[:1] in ("\t", "\r", "\n"):
                text = "'" + text
            cells[key] = text
        writer.writerow(cells)
    return out.getvalue()


def public_mode() -> bool:
    return os.environ.get("SENTINELOPS_PUBLIC_RECORDED") == "1"


def connectivity() -> str:
    if public_mode():
        return "Recorded only"
    try:
        return "Connected" if OllamaProvider(MODEL).available(timeout=1.5) else "Model unavailable"
    except (ModelError, AttributeError, TypeError):
        return "Offline"


def operator_config() -> tuple[str, str] | None:
    if public_mode():
        return None
    secret = os.environ.get("SENTINELOPS_OPERATOR_SECRET", "")
    operator_id = os.environ.get("SENTINELOPS_OPERATOR_ID", "reviewer")
    if len(secret) >= 24 and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", operator_id):
        return secret, operator_id
    return None


def run_live(name: str, database: Path):
    if public_mode():
        raise SafetyDenied("recorded_only")
    existing = scenario(name)
    engine = InvestigationWorkflow(OllamaProvider(MODEL), SQLiteToolAudit(database))
    config = operator_config()
    if config is not None:
        gate = RecoveryApproval(database, config[0], operator_id=config[1])
        return gate.investigate(engine, existing)
    return engine.run(existing), None


@dataclass
class Job:
    database: Path
    thread: Thread
    result: tuple | None = None
    error: str | None = None
    request: ApprovalRequest | None = None
    view: SessionView | None = None


@dataclass
class Workspace:
    directory: TemporaryDirectory = field(
        default_factory=lambda: TemporaryDirectory(
            prefix="sentinelops-dashboard-",
        )
    )
    jobs: dict[str, Job] = field(default_factory=dict)

    def start(self, name: str, runner: Callable | None = None) -> Job:
        if public_mode():
            raise SafetyDenied("recorded_only")
        runner = runner or run_live
        if any(item.thread.is_alive() for item in self.jobs.values()):
            raise ValueError("An investigation is already running in this browser session.")
        if name not in SCENARIOS:
            raise ValueError("Scenario is outside the approved development list.")
        database = Path(self.directory.name) / f"{uuid4().hex}.sqlite3"

        def task():
            try:
                report, request = runner(name, database)
                job.request = request
                job.result = (report, request)
            except Exception:
                job.error = "The investigation could not finish. Check the local service and audit."

        job = Job(database, Thread(target=task, daemon=True))
        self.jobs[name] = job
        job.thread.start()
        return job

    def decide(self, name: str, outcome: str, credential: str):
        if public_mode():
            raise SafetyDenied("recorded_only")
        job = self.jobs.get(name)
        config = operator_config()
        if job is None or job.request is None or config is None:
            raise SafetyDenied("validated_local_session_required")
        gate = RecoveryApproval(job.database, config[0], operator_id=config[1])
        operator = Operator(identifier=config[1], role="human_operator", credential=credential)
        binding = job.request.binding
        job.view = (
            gate.status(binding, operator)
            if outcome == "status"
            else gate.continue_approved(binding, operator)
            if outcome == "continue"
            else gate.resume(Decision(binding=binding, outcome=outcome), operator)
        )
        return job.view


def recorded(name: str):
    traces = read_json(ROOT / "reports/task_05_development_traces.json") or {}
    data = traces.get("runs", {}).get(RECORDED_CASES[name])
    if not data or data.get("report", {}).get("scenario_id") != SCENARIOS[name]:
        return None, [], None, []
    safety = read_json(ROOT / "reports/task_06_safety_traces.json") or {}
    approved = safety.get("approved", {})
    session = approved.get("session") or {}
    binding = session.get("request", {}).get("binding", {})
    matches = binding.get("run_id") == data["report"]["alert"]["run_id"]
    return (
        data["report"],
        data.get("timeline", []),
        session if matches else None,
        approved.get("approval_audit", []) if matches else [],
    )


def audit_rows(database: Path) -> list[dict]:
    tables = {
        "investigation_events": ("occurred_at", "event", "payload"),
        "tool_invocations": (None, None, "payload"),
        "recovery_events": ("occurred_at", "event", "payload"),
    }
    if not database.is_file():
        return []
    result = []
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            for table, columns in tables.items():
                if not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                ).fetchone():
                    continue
                projection = ", ".join(item or "NULL" for item in columns)
                for timestamp, event, raw in db.execute(
                    f"SELECT {projection} FROM {table} ORDER BY sequence"
                ):
                    data = json.loads(raw)
                    result.append(
                        {
                            "occurred_at": timestamp or data.get("occurred_at", ""),
                            "event": event or "diagnostic_gateway",
                            "source": table,
                            "payload": data,
                        }
                    )
    except (sqlite3.Error, ValueError):
        return []
    return sorted(safe_data(result), key=lambda row: row["occurred_at"])


def verify_files(root: Path, manifest_name: str, *, dataset: bool = False):
    manifest = read_json(root / manifest_name)
    if not isinstance(manifest, dict):
        return 0, ["Manifest unavailable"]
    if dataset:
        manifest = manifest.get("sha256")
    if not isinstance(manifest, dict):
        return 0, ["Invalid manifest"]
    failed = []
    for relative, expected in manifest.items():
        if not isinstance(relative, str) or not isinstance(expected, str):
            failed.append("Invalid manifest entry")
            continue
        path = (root / relative).resolve()
        try:
            if not path.is_relative_to(root.resolve()):
                raise ValueError
            with path.open("rb") as stream:
                observed = hashlib.file_digest(stream, "sha256").hexdigest()
            if observed == expected:
                continue
        except (OSError, ValueError):
            pass
        failed.append(relative)
    return len(manifest) - len(failed), failed
