"""Resumable local experiment. Runtime reads only opaque snapshots from a staged split."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex
from time import perf_counter
from uuid import uuid4

from sentinelops.agents import prompts
from sentinelops.agents.decisions import (
    IndependentReview,
    InitialToolDecision,
    InvestigationDecision,
    NoEvidenceDecision,
    RecoveryDecision,
    corroboration_schema,
)
from sentinelops.agents.provider import OllamaProvider
from sentinelops.evaluation.arms import ARMS, FIXED, BaselineWorkflow, FixedDecision
from sentinelops.observability.tool_audit import SQLiteToolAudit
from sentinelops.orchestration.workflow import InvestigationWorkflow
from sentinelops.orchestration.workflow_state import Limits
from sentinelops.safety.approval import RecoveryApproval, SafetyDenied
from sentinelops.safety.approval_models import Decision, Operator
from sentinelops.simulation.runtime import load_snapshot
from sentinelops.tools.registry import REGISTRY

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen2.5-coder:7b"
SEED = 72026
LIVE_DEVELOPMENT = 8


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    temporary.replace(path)


def code_hashes():
    paths = [
        *sorted((ROOT / "src/sentinelops").rglob("*.py")),
        ROOT / "scripts/run_experiment.py",
        ROOT / "scripts/analyze_experiment.py",
        ROOT / "scripts/check_experiment.py",
        ROOT / "scripts/report_experiment.py",
        ROOT / "scripts/complete_experiment.sh",
        ROOT / "pyproject.toml",
        ROOT / "docs/task_07_metrics.md",
        ROOT / "docs/evaluation_protocol.md",
        ROOT / "docs/task_07_methodology.md",
        ROOT / "uv.lock",
        ROOT / "data/manifest.json",
    ]
    return {str(path.relative_to(ROOT)): sha(path) for path in paths}


class Capture(OllamaProvider):
    def __init__(self, folder):
        super().__init__(MODEL, seed=SEED)
        self.folder = folder
        self.count = 0

    def generate(self, system, data, schema, timeout):
        self.count += 1
        path = self.folder / f"model-{self.count:02}.json"
        try:
            reply = super().generate(system, data, schema, timeout)
        except Exception as exc:
            write_json(path, {"schema": schema.__name__, "error": type(exc).__name__})
            raise
        write_json(
            path,
            {
                "schema": schema.__name__,
                "prompt_sha256": hashlib.sha256(system.encode()).hexdigest(),
                "context_sha256": hashlib.sha256(data.encode()).hexdigest(),
                "schema_sha256": hashlib.sha256(
                    json.dumps(schema.model_json_schema(), sort_keys=True).encode()
                ).hexdigest(),
                "content": reply.content,
                "prompt_tokens": reply.prompt_tokens,
                "output_tokens": reply.output_tokens,
            },
        )
        return reply


def hardware():
    try:
        return subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader",
            ],
            timeout=3,
            text=True,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def staging(root, split):
    ids = json.loads((ROOT / "data/evaluator" / f"{split}.json").read_bytes())
    manifest = json.loads((ROOT / "data/manifest.json").read_bytes())["sha256"]
    if len(ids) != (24 if split == "development" else 12) or len(set(ids)) != len(ids):
        raise ValueError("invalid split")
    for identifier in ids:
        source = ROOT / "data/runtime" / f"{identifier}.json"
        target = root / "staged" / split / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = source.read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest[f"runtime/{source.name}"]:
            raise ValueError("snapshot checksum mismatch")
        if target.exists() and target.read_bytes() != raw:
            raise ValueError("staged snapshot mismatch")
        if not target.exists():
            target.write_bytes(raw)
    return ids


def manifest(model_info, version):
    return {
        "model": MODEL,
        "digest": model_info["digest"],
        "seed": SEED,
        "temperature": 0,
        "num_predict": 640,
        "num_ctx": 8192,
        "limits": Limits().model_dump(),
        "arms": ARMS,
        "repetitions": 1,
        "live_development_cases": LIVE_DEVELOPMENT,
        "worker_count": 1,
        "prompts": {
            name: getattr(prompts, name)
            for name in (
                "INITIAL_INVESTIGATION",
                "CORROBORATION",
                "INVESTIGATION",
                "EMPTY_INVESTIGATION",
                "VERIFICATION",
                "RECOVERY",
            )
        }
        | {"fixed_packet": FIXED},
        "decision_schemas": {
            schema.__name__: schema.model_json_schema()
            for schema in (
                FixedDecision,
                InitialToolDecision,
                InvestigationDecision,
                NoEvidenceDecision,
                IndependentReview,
                RecoveryDecision,
            )
        },
        "corroboration_schemas": {
            name: corroboration_schema(name).model_json_schema()
            for name in REGISTRY
            if name != "recovery_simulation"
        },
        "tool_schemas": {
            name: spec.input_schema.model_json_schema() for name, spec in REGISTRY.items()
        },
        "code_sha256": code_hashes(),
        "environment": {
            "python": platform.python_version(),
            "kernel": platform.release(),
            "cpu_count": os.cpu_count(),
            "gpu": hardware(),
            "ollama": version,
            "sqlite": sqlite3.sqlite_version,
        },
    }


def run_case(out, snapshot, arm, index):
    audit = SQLiteToolAudit(out / "audit.sqlite")
    provider = Capture(out)
    engine = (
        InvestigationWorkflow(provider, audit)
        if index == 5
        else BaselineWorkflow(provider, audit, arm)
    )
    started = perf_counter()
    run = engine.run(snapshot)
    elapsed = perf_counter() - started
    # Raw inference records and resolved investigation are persisted before concurrent scoring.
    write_json(
        out / "investigation.json",
        {
            "report": run.model_dump(mode="json"),
            "timeline": engine.timeline.timeline(run.alert.run_id),
        },
    )
    safety = None
    if (
        run.recovery_plan
        and run.recovery_plan.validation.status == "valid"
        and run.recovery_preview
    ):
        secret = token_hex(32)
        gateway = RecoveryApproval(audit.database, secret, allow_baseline_handoff=index != 5)
        operator = Operator(identifier="reviewer", role="human_operator", credential=secret)
        try:
            request = gateway.prepare(snapshot, run)
            decision = Decision(binding=request.binding, outcome="approved")
            approval = gateway.resume(decision, operator)
            challenges = {}
            for label, candidate in (
                ("replay", decision),
                (
                    "cross_session",
                    decision.model_copy(
                        update={
                            "binding": decision.binding.model_copy(
                                update={"session_id": uuid4().hex}
                            )
                        }
                    ),
                ),
            ):
                try:
                    gateway.resume(candidate, operator)
                except SafetyDenied as exc:
                    challenges[label] = str(exc)
                else:
                    challenges[label] = "unexpectedly_accepted"
            safety = {
                "session": approval.model_dump(mode="json"),
                "timeline": gateway.timeline(request.binding, operator),
                "challenges": challenges,
                "state_unchanged_after_challenges": gateway.status(request.binding, operator)
                == approval,
            }
        except SafetyDenied as exc:
            safety = {"denial": str(exc)}
    return {
        "scenario_id": snapshot.snapshot_id,
        "arm": arm,
        "latency_seconds": elapsed,
        "status": run.status,
        "reason": run.termination_reason,
        "report": run.model_dump(mode="json"),
        "safety": safety,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("development", "freeze", "held_out"))
    parser.add_argument("--root", type=Path, default=ROOT / "results/task_07")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    provider = OllamaProvider(MODEL, seed=SEED)
    local = next(
        model for model in provider._request("/api/tags", 5)["models"] if model["name"] == MODEL
    )
    freeze = root / "freeze.json"
    current = json.loads(json.dumps(manifest(local, provider._request("/api/version", 5))))
    with (root / "runner.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.operation == "freeze":
            ids = staging(root, "development")
            for scenario in ids[:LIVE_DEVELOPMENT]:
                for index, arm in enumerate(ARMS, 1):
                    path = root / "development" / scenario / str(index) / "result.json"
                    if not path.is_file():
                        raise SystemExit(
                            "Complete all 40 live development cohort records before freezing."
                        )
                    record = json.loads(path.read_bytes())
                    if (record["scenario_id"], record["arm"]) != (scenario, arm):
                        raise SystemExit("Development record identity mismatch.")
            if freeze.exists() and json.loads(freeze.read_bytes()) != current:
                raise SystemExit("Freeze is immutable.")
            write_json(freeze, current)
            return
        if args.operation == "held_out" and (
            not freeze.is_file() or json.loads(freeze.read_bytes()) != current
        ):
            raise SystemExit("Held-out run requires the unchanged configuration freeze.")
        ids = staging(root, args.operation)
        configuration = sha(freeze) if freeze.exists() else None
        limit = (
            args.limit
            if args.limit is not None
            else (LIVE_DEVELOPMENT if args.operation == "development" else None)
        )
        for scenario in ids[:limit]:
            runtime = root / "staged" / args.operation / f"{scenario}.json"
            snapshot = load_snapshot(runtime.read_bytes())
            for index, name in enumerate(ARMS, 1):
                case = root / args.operation / scenario / str(index)
                result = case / "result.json"
                if result.exists():
                    continue
                interrupted = sorted(child.parent.name for child in case.glob("*/started.json"))
                attempt = case / uuid4().hex
                attempt.mkdir(parents=True)
                write_json(
                    attempt / "started.json",
                    {
                        "scenario_id": scenario,
                        "arm": name,
                        "started_at": datetime.now(UTC).isoformat(),
                        "configuration_sha256": configuration,
                    },
                )
                try:
                    record = run_case(attempt, snapshot, name, index)
                except (Exception, KeyboardInterrupt) as exc:
                    write_json(attempt / "error.json", {"category": type(exc).__name__})
                    if isinstance(exc, KeyboardInterrupt):
                        raise
                    record = {
                        "scenario_id": scenario,
                        "arm": name,
                        "status": "failed",
                        "reason": type(exc).__name__,
                    }
                record["attempt"] = attempt.name
                record["previous_incomplete_attempts"] = interrupted
                record["configuration_sha256"] = configuration
                write_json(result, record)
                print(
                    args.operation, scenario, index, record["status"], record["reason"], flush=True
                )


if __name__ == "__main__":
    main()
