"""Summarize captured Task 04 and Task 05 development runs without inference."""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def summarize(case: dict) -> dict:
    report = case["report"]
    timeline = case["timeline"]
    calls = report["model_calls"]
    tools = report["tool_history"]
    ledger = {row["evidence_id"] for row in report["evidence"]}
    cited = {
        key
        for candidate in report["candidates"]
        for key in (*candidate["evidence_ids"], *candidate["contrary_ids"])
    }
    for review in report["reviews"]:
        cited.update(review["supporting_ids"])
        cited.update(review["contradictory_ids"])
    if report["candidate_recovery"]:
        for item in report["candidate_recovery"]["actions"]:
            cited.update(item["evidence_ids"])
    validation = [event["payload"] for event in timeline if event["event"] == "recovery_validation"]
    first = datetime.fromisoformat(timeline[0]["occurred_at"])
    last = datetime.fromisoformat(timeline[-1]["occurred_at"])
    return {
        "scenario_id": report["scenario_id"],
        "status": report["status"],
        "termination_reason": report["termination_reason"],
        "verified_cause": (report.get("verified") or {}).get("cause"),
        "verification_outcomes": [review["outcome"] for review in report["reviews"]],
        "recovery_validation": validation[-1] if validation else None,
        "recovery_preview": (report.get("recovery_preview") or {}).get("recovery_status"),
        "unique_cited_ids": len(cited),
        "collected_cited_ids": len(cited & ledger),
        "tool_statuses": Counter(tool["status"] for tool in tools),
        "model_statuses": Counter(call["status"] for call in calls),
        "model_calls": len(calls),
        "tool_calls": len(tools),
        "elapsed_seconds": round((last - first).total_seconds(), 3),
        "prompt_tokens": sum(call.get("prompt_tokens") or 0 for call in calls),
        "output_tokens": sum(call.get("output_tokens") or 0 for call in calls),
        "token_reporting_calls": sum(
            call.get("prompt_tokens") is not None and call.get("output_tokens") is not None
            for call in calls
        ),
    }


def main():
    reports = ROOT / "reports"
    development = set(json.loads((ROOT / "data/evaluator/development.json").read_bytes()))
    result = {}
    expected = None
    for version, name in (
        ("task_04", "investigation_demo_traces.json"),
        ("task_05", "task_05_development_traces.json"),
    ):
        artifact = json.loads((reports / name).read_bytes())
        cases = artifact["runs"]
        ids = {run["report"]["scenario_id"] for run in cases.values()}
        if len(ids) != 3 or not ids <= development or (expected and ids != expected):
            raise ValueError("Comparison requires three matching development scenarios")
        expected = ids
        result[version] = {
            "model": artifact["model"],
            "cases": {key: summarize(case) for key, case in cases.items()},
        }
    (reports / "task_05_comparison.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
