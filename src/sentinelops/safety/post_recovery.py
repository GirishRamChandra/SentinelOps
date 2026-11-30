"""Verify synthetic postconditions and residual service symptoms."""

import hashlib
from datetime import datetime

from sentinelops.safety.approval_models import ApprovalRequest, StateObservation, Verification
from sentinelops.simulation.runtime import RULES, Transition
from sentinelops.simulation.schemas import Service, ServiceState

HEALTH_FLAGS = (
    "connected",
    "process_healthy",
    "config_valid",
    "release_healthy",
    "policy_valid",
    "capacity_normal",
)


def verify_recovery(
    request: ApprovalRequest,
    primary_service: Service,
    before: tuple[ServiceState, ...],
    transition: Transition,
    occurred_at: datetime,
) -> Verification:
    after = {item.service: item for item in transition.services}
    targets = {primary_service, *request.plan.affected_services}
    symptoms = [
        f"{service}.{flag} remains false"
        for service in sorted(targets)
        for flag in HEALTH_FLAGS
        if not getattr(after[service], flag)
    ]
    risks = []
    for result in transition.outcomes:
        action = result.action
        rule = RULES[action.kind]
        if getattr(after[action.service], rule.flag) != rule.value:
            symptoms.append(f"{action.service}.{rule.flag} did not reach its intended value")
        if result.status != "applied":
            risks.append(f"{action.kind} on {action.service}: {result.detail}")
        elif action.kind == "isolate_service":
            risks.append(f"{action.service} remains isolated")
    if any(
        item.action.kind in {"suspend_account", "revoke_sessions"} for item in transition.outcomes
    ):
        if after["auth"].account_enabled:
            symptoms.append("The identity remains enabled.")
        if after["auth"].sessions_active:
            symptoms.append("Active identity sessions remain.")
    changed = any(after[item.service] != item for item in before)
    outcome = (
        "complete"
        if changed and not symptoms and not risks and transition.status == "applied"
        else "partial"
        if changed
        else "unsuccessful"
    )
    evidence = tuple(
        StateObservation(
            evidence_id=hashlib.sha256(
                f"{request.binding.session_id}:{phase}:{item.service}".encode()
            ).hexdigest()[:24],
            phase=phase,
            observed_at=occurred_at,
            state=item,
        )
        for phase, records in (("before", before), ("after", transition.services))
        for item in records
        if item.service in targets
    )
    return Verification(
        outcome=outcome,
        symptoms=tuple(dict.fromkeys(symptoms)),
        unresolved_risks=tuple(dict.fromkeys(risks)),
        evidence=evidence,
    )
