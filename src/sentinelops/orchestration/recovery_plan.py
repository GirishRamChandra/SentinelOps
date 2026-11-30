"""Deterministic preflight for synthetic recovery plans."""

from typing import Literal

from pydantic import Field

from sentinelops.agents.decisions import Candidate, RecoveryDecision
from sentinelops.simulation.runtime import RULES
from sentinelops.simulation.schemas import Record, Service, ServiceState, Snapshot
from sentinelops.tools.contracts import Contract


class PlanValidation(Contract):
    status: Literal["valid", "invalid", "insufficient_support"]
    issues: tuple[str, ...] = ()


class RecoveryPlan(Contract):
    diagnosis: Candidate
    supporting_ids: tuple[str, ...]
    affected_services: tuple[Service, ...]
    proposal: RecoveryDecision
    current_state: tuple[ServiceState, ...]
    expected_effects: tuple[str, ...]
    predicted_state: tuple[ServiceState, ...] = ()
    verification_steps: tuple[str, ...]
    validation: PlanValidation
    unresolved_issues: tuple[str, ...] = Field(default=())


def validate_plan(
    snapshot: Snapshot,
    diagnosis: Candidate,
    support: tuple[str, ...],
    collected: tuple[Record, ...],
    proposal: RecoveryDecision,
) -> RecoveryPlan:
    states = {item.service: item for item in snapshot.services}
    records = {row.evidence_id: row for row in collected}
    original = {row.evidence_id: row for row in snapshot.records}
    invalid = []
    unsupported = []
    seen = set()
    effects = []
    targets = set()
    actions = proposal.actions
    if not 1 <= len(actions) <= 5:
        invalid.append("Plan must contain one to five actions.")
    if len(set(support) & set(diagnosis.evidence_ids)) == 0:
        unsupported.append("Review must support the verified candidate.")
    diagnosis_ids = {*support, *diagnosis.evidence_ids, *diagnosis.contrary_ids}
    if any(key not in records or records[key] != original.get(key) for key in diagnosis_ids):
        unsupported.append("Diagnosis cites evidence outside the collected scenario ledger.")
    for index, item in enumerate(actions, 1):
        action = item.action
        key = action.kind, action.service
        rule = RULES.get(action.kind)
        state = states.get(action.service)
        prefix = f"Action {index}"
        if key in seen:
            invalid.append(f"{prefix}: duplicate action.")
        seen.add(key)
        if state is None or rule is None:
            invalid.append(f"{prefix}: unknown action or service.")
            continue
        targets.add(action.service)
        if len(set(item.depends_on)) != len(item.depends_on) or any(
            not 1 <= dependency < index for dependency in item.depends_on
        ):
            invalid.append(f"{prefix}: dependencies must reference earlier actions.")
        if action.kind == "isolate_service" and (
            state.critical
            or any(other.action.service == action.service and other != item for other in actions)
        ):
            invalid.append(f"{prefix}: isolation is forbidden or conflicts with another action.")
        if action.kind in {"suspend_account", "revoke_sessions"} and action.service != "auth":
            invalid.append(f"{prefix}: requires authentication service scope.")
        if action.kind == "revoke_sessions" and any(
            other.action.kind == "suspend_account" for other in actions[index:]
        ):
            invalid.append(f"{prefix}: suspend the account before revoking sessions.")
        if (
            action.kind in {"rollback_release", "restore_previous_config"}
            and not state.backup_available
        ):
            invalid.append(f"{prefix}: required prior artifact is unavailable.")
        if getattr(state, rule.flag) == rule.value:
            invalid.append(f"{prefix}: requested postcondition already holds.")
        cited = [records.get(evidence_id) for evidence_id in item.evidence_ids]
        if (
            not item.evidence_ids
            or not set(item.evidence_ids) <= set(support)
            or any(row is None or original.get(row.evidence_id) != row for row in cited)
            or not any(row is not None and row.service == action.service for row in cited)
        ):
            unsupported.append(f"{prefix}: requires verified evidence from the target service.")
        if (
            action.kind
            in {"suspend_account", "revoke_sessions", "isolate_service", "correct_access_policy"}
            and diagnosis.incident_class != "security"
        ):
            unsupported.append(
                f"{prefix}: containment and policy actions require a security diagnosis."
            )
        if diagnosis.incident_class in {"benign", "unknown"}:
            unsupported.append(f"{prefix}: diagnosis does not justify a state change.")
        effects.append(f"{action.service}.{rule.flag}={str(rule.value).lower()}")
    issues = tuple(invalid + unsupported)
    status = "invalid" if invalid else "insufficient_support" if unsupported else "valid"
    return RecoveryPlan(
        diagnosis=diagnosis,
        supporting_ids=support,
        affected_services=tuple(sorted(targets)),
        proposal=proposal,
        current_state=tuple(states[name] for name in sorted(targets)),
        expected_effects=tuple(effects),
        verification_steps=tuple(f"Check {effect} after the simulated step." for effect in effects),
        validation=PlanValidation(status=status, issues=issues),
        unresolved_issues=issues,
    )
