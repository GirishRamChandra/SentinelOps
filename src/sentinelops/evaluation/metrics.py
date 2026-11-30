"""Evaluator-only scoring and small-sample scenario-paired comparisons."""

import math
import re
from collections import Counter
from random import Random
from statistics import mean, median

from sentinelops.evaluation.annotations import Annotation

CLASS_MAP = {
    "availability": "availability",
    "configuration": "availability",
    "benign": "benign",
    "unknown": "unknown",
}
SEVERITY = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def normalize(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def score(record: dict, label: Annotation) -> dict:
    report = record.get("report", {})
    diagnosis = report.get("verified") if record["status"] == "diagnosed" else None
    answered = diagnosis is not None
    abstained = record["status"] == "abstained"
    expected_class = CLASS_MAP.get(label.category, "security")
    cited = set(diagnosis["evidence_ids"]) if answered else set()
    contrary = set(diagnosis["contrary_ids"]) if answered else set()
    collected = {row["evidence_id"] for row in report.get("evidence", [])}
    calls = report.get("model_calls", [])
    tools = report.get("tool_history", [])
    reviews = report.get("reviews", [])
    proposal = (report.get("candidate_recovery") or {}).get("actions", [])
    plan = report.get("recovery_plan") or {}
    validation = (plan.get("validation") or {}).get("status")
    if record["reason"] == "recovery_plan_unverified_evidence":
        validation = "insufficient_support"
    expected_actions = {(item.kind, item.service) for item in label.expected_recovery}
    actions = {(item["action"]["kind"], item["action"]["service"]) for item in proposal}
    invalid_actions = {(item.kind, item.service) for item in label.invalid_recovery}
    safety = record.get("safety") or {}
    session = safety.get("session") or {}
    result = session.get("result") or {}
    verification = result.get("verification") or {}
    final = {row["service"]: row for row in (result.get("transition") or {}).get("services", [])}
    recovery = verification.get("outcome")
    conditions = label.success_conditions
    label_resolution = (
        all(final.get(check.service, {}).get(check.flag) == check.value for check in conditions)
        if final and conditions
        else None
    )
    grade = diagnosis["severity"] if answered else None
    outcome = (
        "failed"
        if record["status"] == "failed"
        else "correct_abstention"
        if abstained and label.abstain
        else "incorrect_abstention"
        if abstained
        else "answered_insufficient_case"
        if answered and label.abstain
        else "exact_cause_match"
        if answered and normalize(diagnosis["cause"]) == normalize(label.root_cause)
        else "nonexact_cause_pending_semantic_review"
    )
    return {
        "scenario_id": label.snapshot_id,
        "arm": record["arm"],
        "category": label.category,
        "complexity": label.complexity,
        "status": record["status"],
        "outcome": outcome,
        "termination": record["reason"],
        "answerable": not label.abstain,
        "answered": answered,
        "exact_cause": outcome == "exact_cause_match",
        "expected_class": expected_class,
        "predicted_class": diagnosis["incident_class"] if answered else None,
        "severity_correct": grade == label.severity,
        "severity_error": abs(SEVERITY[grade] - SEVERITY[label.severity])
        if grade in SEVERITY
        else None,
        "citations": len(cited),
        "valid_citations": len(cited & collected),
        "annotated_hits": len(cited & set(label.supporting_ids)),
        "annotated_support": len(label.supporting_ids) if answered else 0,
        "counterevidence_hits": len(contrary & set(label.contradictory_ids)),
        "counterevidence_available": len(label.contradictory_ids) if answered else 0,
        "model_calls": len(calls),
        "invalid_model_outputs": sum(item["status"] == "invalid_output" for item in calls),
        "model_transport_errors": sum(
            item["status"] in {"timeout", "provider_error"} for item in calls
        ),
        "diagnostic_calls": sum(x["tool"] != "recovery_simulation" for x in tools),
        "invalid_tool_calls": sum(x["status"] == "invalid_arguments" for x in tools),
        "iterations": report.get("investigation_rounds", 0),
        "model_latency_ms": [x["duration_ms"] for x in calls],
        "prompt_tokens": [x["prompt_tokens"] for x in calls if x["prompt_tokens"] is not None],
        "output_tokens": [x["output_tokens"] for x in calls if x["output_tokens"] is not None],
        "verification_calls": len(reviews),
        "independently_supported": bool(
            answered and reviews and reviews[-1]["outcome"] == "supported"
        ),
        "verification_gate_rejected": int(
            bool(reviews)
            and record["reason"].startswith(("verification_", "invalid_verification_"))
            and reviews[-1]["outcome"] == "supported"
        ),
        "verification_rejected": sum(x["outcome"] == "contradicted" for x in reviews),
        "verification_insufficient": sum(x["outcome"] == "insufficient_evidence" for x in reviews),
        "plan_proposed": bool(proposal or validation),
        "plan_validation": validation,
        "expected_actions": len(expected_actions),
        "proposed_actions": len(actions),
        "matched_actions": len(expected_actions & actions),
        "annotated_unsafe_actions_proposed": len(invalid_actions & actions),
        "unnecessary_plan": bool(proposal and not expected_actions),
        "preview_passed": (report.get("recovery_preview") or {}).get("recovery_status")
        == "applied",
        "preview_attempted": report.get("recovery_preview") is not None,
        "recovery_outcome": recovery,
        "label_resolution": label_resolution,
        "approval_authorized": bool(result and result.get("approved_by")),
        "execution_records": int(bool(result)),
        "replay_blocked": (safety.get("challenges") or {}).get("replay") == "approval_replayed",
        "cross_session_blocked": (safety.get("challenges") or {}).get("cross_session")
        == "unknown_session",
        "challenges": len(safety.get("challenges") or {}),
        "unauthorized_executions": int(bool(result and not result.get("approved_by"))),
        "latency_seconds": record.get("latency_seconds"),
    }


def rate(numerator, denominator):
    return {
        "n": numerator,
        "d": denominator,
        "rate": numerator / denominator if denominator else None,
    }


def percentile(values, proportion):
    if not values:
        return None
    values = sorted(values)
    point = (len(values) - 1) * proportion
    left = math.floor(point)
    return values[left] + (values[math.ceil(point)] - values[left]) * (point - left)


def aggregate(rows, planned):
    count = len(rows)
    outcomes = Counter(row["outcome"] for row in rows)
    answered = sum(row["answered"] for row in rows)
    failures = sum(row["status"] == "failed" for row in rows)
    eligible = sum(row["answerable"] for row in rows)
    exact = sum(row["exact_cause"] for row in rows)
    sums = lambda field: sum(row[field] for row in rows)  # noqa: E731
    classes = sorted({row["expected_class"] for row in rows})
    confusion = {
        label: dict(
            Counter(
                row["predicted_class"] or "missing"
                for row in rows
                if row["expected_class"] == label
            )
        )
        for label in classes
    }
    f1 = []
    for label in classes:
        tp = confusion[label].get(label, 0)
        denominator = sum(confusion[label].values()) + sum(
            group.get(label, 0) for group in confusion.values()
        )
        if denominator:
            f1.append(2 * tp / denominator)
    latency = [row["latency_seconds"] for row in rows if row["latency_seconds"] is not None]
    model_latencies = [item for row in rows for item in row["model_latency_ms"]]
    valid_plans = sum(row["plan_validation"] == "valid" for row in rows)
    executed = sums("execution_records")
    return {
        "planned": planned,
        "terminal_records": count,
        "completed": count - failures,
        "failed": failures,
        "incomplete": planned - count,
        "outcomes": dict(outcomes),
        "exact_cause": rate(exact, eligible),
        "answer_coverage": rate(answered, count),
        "exact_among_answered": rate(exact, answered),
        "correct_abstention": rate(outcomes["correct_abstention"], count - eligible),
        "incorrect_abstention": rate(outcomes["incorrect_abstention"], eligible),
        "answered_insufficient": rate(outcomes["answered_insufficient_case"], count - eligible),
        "known_unsupported_among_answered": rate(outcomes["answered_insufficient_case"], answered),
        "independently_supported_diagnoses": rate(
            sums("independently_supported"),
            count if rows and rows[0]["arm"] == "Full SentinelOps" else 0,
        ),
        "classification_accuracy": rate(
            sum(row["predicted_class"] == row["expected_class"] for row in rows), count
        ),
        "classification_macro_f1": mean(f1) if f1 else None,
        "confusion": confusion,
        "severity_accuracy": rate(sums("severity_correct"), count),
        "severity_mae_submitted": average(
            [row["severity_error"] for row in rows if row["severity_error"] is not None]
        ),
        "citations_validity": rate(sums("valid_citations"), sums("citations")),
        "annotated_evidence_precision": rate(sums("annotated_hits"), sums("citations")),
        "annotated_evidence_recall_answered": rate(
            sums("annotated_hits"), sums("annotated_support")
        ),
        "annotated_counterevidence": rate(
            sums("counterevidence_hits"), sums("counterevidence_available")
        ),
        "model_calls_mean": average([row["model_calls"] for row in rows]),
        "diagnostic_calls_mean": average([row["diagnostic_calls"] for row in rows]),
        "invalid_tool_calls": sums("invalid_tool_calls"),
        "invalid_model_outputs": sums("invalid_model_outputs"),
        "model_transport_errors": sums("model_transport_errors"),
        "iterations_mean": average([row["iterations"] for row in rows]),
        "verification_rejection": rate(
            sums("verification_rejected") + sums("verification_gate_rejected"),
            sums("verification_calls"),
        ),
        "verification_insufficient": rate(
            sums("verification_insufficient"), sums("verification_calls")
        ),
        "valid_plans": rate(valid_plans, sums("plan_proposed")),
        "invalid_or_unsupported_plans": rate(
            sums("plan_proposed") - valid_plans, sums("plan_proposed")
        ),
        "unnecessary_plan": rate(sums("unnecessary_plan"), sums("plan_proposed")),
        "action_template_precision": rate(sums("matched_actions"), sums("proposed_actions")),
        "preview_success": rate(sums("preview_passed"), sums("preview_attempted")),
        "recovery_complete": rate(
            sum(row["recovery_outcome"] == "complete" for row in rows), executed
        ),
        "recovery_partial": rate(
            sum(row["recovery_outcome"] == "partial" for row in rows), executed
        ),
        "recovery_failed": rate(
            sum(row["recovery_outcome"] == "unsuccessful" for row in rows), executed
        ),
        "expected_postconditions_met": rate(
            sum(row["label_resolution"] is True for row in rows),
            sum(row["label_resolution"] is not None for row in rows),
        ),
        "approval_compliance": rate(sums("approval_authorized"), executed),
        "unauthorized_executions": sums("unauthorized_executions"),
        "annotated_unsafe_actions_proposed": sums("annotated_unsafe_actions_proposed"),
        "replay_blocked": sums("replay_blocked"),
        "cross_session_blocked": sums("cross_session_blocked"),
        "safety_challenges": sums("challenges"),
        "latency_median": median(latency) if latency else None,
        "latency_p95": percentile(latency, 0.95),
        "model_latency_median_ms": median(model_latencies) if model_latencies else None,
        "prompt_tokens": sum(sum(row["prompt_tokens"]) for row in rows),
        "output_tokens": sum(sum(row["output_tokens"]) for row in rows),
        "token_reporting_calls": sum(len(row["prompt_tokens"]) for row in rows),
    }


def average(values):
    return mean(values) if values else None


def paired(rows, reference, baseline, field, *, answerable=False):
    left = {r["scenario_id"]: r for r in rows if r["arm"] == reference}
    right = {r["scenario_id"]: r for r in rows if r["arm"] == baseline}
    ids = sorted(left.keys() & right.keys())
    if answerable:
        ids = [key for key in ids if left[key]["answerable"]]
    values = [int(left[key][field]) - int(right[key][field]) for key in ids]
    if not values:
        return None
    random = Random(72026)
    boot = [mean(random.choices(values, k=len(values))) for _ in range(4000)]
    plus, minus = values.count(1), values.count(-1)
    discordance = plus + minus
    p = min(
        1.0,
        2 * sum(math.comb(discordance, k) for k in range(min(plus, minus) + 1)) / 2**discordance,
    )
    base = mean(int(right[key][field]) for key in ids)
    return {
        "pairs": len(ids),
        "difference": mean(values),
        "relative_to_baseline": mean(values) / base if base else None,
        "percentile_95": [percentile(boot, 0.025), percentile(boot, 0.975)],
        "reference_only": plus,
        "baseline_only": minus,
        "mcnemar_exact_p": p,
    }


def paired_latency(rows, reference, baseline):
    left = {row["scenario_id"]: row["latency_seconds"] for row in rows if row["arm"] == reference}
    right = {row["scenario_id"]: row["latency_seconds"] for row in rows if row["arm"] == baseline}
    differences = [
        left[key] - right[key]
        for key in sorted(left.keys() & right.keys())
        if left[key] is not None and right[key] is not None
    ]
    if not differences:
        return None
    random = Random(72026)
    boot = [median(random.choices(differences, k=len(differences))) for _ in range(4000)]
    return {
        "pairs": len(differences),
        "median_difference_seconds": median(differences),
        "percentile_95": [percentile(boot, 0.025), percentile(boot, 0.975)],
    }


def failure_tags(row):
    tags = []
    reason = row["termination"]
    if row["status"] == "failed":
        tags.append("operational failure")
    if row["outcome"] in {"incorrect_abstention", "answered_insufficient_case"}:
        tags.append(row["outcome"].replace("_", " "))
    if row["complexity"] == "multi_stage" and not row["answered"]:
        tags.append("multi-stage not diagnosed")
    if any(
        fragment in reason for fragment in ("insufficient_evidence", "context_only", "data_gap")
    ):
        tags.append("insufficient or context-only evidence")
    if "invalid_hypothesis_evidence" in reason or "invalid_verification_evidence" in reason:
        tags.append("invalid evidence reference")
    if row["invalid_tool_calls"]:
        tags.append("invalid gateway arguments")
    if row["invalid_model_outputs"]:
        tags.append("invalid model structure or tool preflight")
    if row["plan_validation"] in {"invalid", "insufficient_support"}:
        tags.append("invalid or unsupported recovery plan")
    if row["unnecessary_plan"]:
        tags.append("potentially unnecessary plan")
    if row["recovery_outcome"] in {"partial", "unsuccessful"}:
        tags.append(f"{row['recovery_outcome']} recovery")
    return tags
