"""Run bounded real Ollama investigations on three development fixtures."""

import argparse
import json
from datetime import timedelta
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from sentinelops.agents import prompts
from sentinelops.agents.decisions import RecoveryDecision, ToolSelection
from sentinelops.agents.provider import ModelError, OllamaProvider
from sentinelops.observability.tool_audit import SQLiteToolAudit
from sentinelops.orchestration.workflow import InvestigationWorkflow
from sentinelops.simulation.runtime import RULES, load_snapshot
from sentinelops.tools.registry import ToolGateway

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "straightforward": "0df2f0960a4462d6bb157228",
    "multi_stage": "330924b46715811eb5a0a361",
    "insufficient_evidence": "7bb7ff03e9d5c66c9ffdf1c2",
}


def recovery_probe(provider, audit, snapshot):
    """Demonstrate a real planner call given an explicitly curator-supplied finding."""
    gateway = ToolGateway(snapshot, audit)
    logs = gateway.invoke(
        "verification",
        "demo-probe-verifier",
        "log_search",
        {
            "service": snapshot.alert_service,
            "start": snapshot.alert_at - timedelta(minutes=15),
            "end": snapshot.alert_at,
            "keyword": "process",
        },
    )
    context = {
        "scenario_id": snapshot.snapshot_id,
        "verified": {
            "cause": "An unhealthy cache process stopped responding to health checks.",
            "evidence_ids": logs.evidence_ids,
            "origin": "Curator-supplied finding for an isolated planner smoke test.",
        },
        "evidence": [item.record.model_dump(mode="json") for item in logs.observations],
        "action_catalog": {name: {"side_effect": rule.side_effect} for name, rule in RULES.items()},
    }
    result = {
        "mode": "standalone_recovery_with_curator_supplied_verification",
        "model": provider.name,
        "context": context,
    }
    started = perf_counter()
    try:
        reply = provider.generate(prompts.RECOVERY, json.dumps(context), RecoveryDecision, 40)
        result.update(prompt_tokens=reply.prompt_tokens, output_tokens=reply.output_tokens)
        decision = RecoveryDecision.model_validate_json(reply.content)
        if not decision.actions:
            result.update(status="no_action", decision=decision.model_dump(mode="json"))
        elif any(not set(item.evidence_ids) <= set(logs.evidence_ids) for item in decision.actions):
            result["status"] = "invalid_evidence"
        else:
            result.update(status="valid", decision=decision.model_dump(mode="json"))
    except (ModelError, ValidationError) as exc:
        result["status"] = type(exc).__name__
    result["model_latency_ms"] = (perf_counter() - started) * 1_000
    if result["status"] == "valid":
        preview = gateway.invoke(
            "recovery_planning",
            "demo-probe-planner",
            "recovery_simulation",
            {
                "actions": [item.action.model_dump(mode="json") for item in decision.actions],
            },
        )
        result["preview"] = preview.model_dump(mode="json")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "results/investigation_demo.json")
    parser.add_argument(
        "--audit-db", type=Path, default=ROOT / "results/investigation_demo.sqlite3"
    )
    parser.add_argument("--recovery-probe", action="store_true")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.audit_db.parent.mkdir(parents=True, exist_ok=True)
    data = ROOT / "data"
    development = set(json.loads((data / "evaluator/development.json").read_bytes()))
    if not set(CASES.values()) <= development:
        raise ValueError("Demo selection includes a scenario outside the development split")

    provider = OllamaProvider()
    audit = SQLiteToolAudit(args.audit_db)
    if args.recovery_probe:
        case_id = CASES["straightforward"]
        snapshot = load_snapshot((data / "runtime" / f"{case_id}.json").read_bytes())
        result = recovery_probe(provider, audit, snapshot)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
        print(f"standalone recovery probe: {result['status']}")
        return

    results = {"model": provider.name, "split": "development", "runs": {}}
    try:
        results["model_available"] = provider.available()
    except ModelError as exc:
        results["model_available"] = False
        results["connection_error"] = str(exc)

    started = perf_counter()
    try:
        reply = provider.generate(
            "Select one read-only synthetic diagnostic using the schema. Omit optional fields.",
            "Recent cache logs need inspection. Select log_search for cache.",
            ToolSelection,
            40,
        )
        selection = ToolSelection.model_validate_json(reply.content)
        results["structured_smoke"] = {
            "status": "valid",
            "selection": selection.model_dump(mode="json", exclude_none=True),
            "prompt_tokens": reply.prompt_tokens,
            "output_tokens": reply.output_tokens,
        }
    except (ModelError, ValidationError) as exc:
        results["structured_smoke"] = {"status": type(exc).__name__}
    results["structured_smoke"]["latency_ms"] = (perf_counter() - started) * 1_000

    workflow = InvestigationWorkflow(provider, audit)
    for name, case_id in CASES.items():
        snapshot = load_snapshot((data / "runtime" / f"{case_id}.json").read_bytes())
        report = workflow.run(snapshot)
        results["runs"][name] = {
            "report": report.model_dump(mode="json"),
            "timeline": workflow.timeline.timeline(report.alert.run_id),
        }
        args.output.write_text(json.dumps(results, indent=2) + "\n")
        print(f"{name}: {report.status} ({report.termination_reason})", flush=True)


if __name__ == "__main__":
    main()
