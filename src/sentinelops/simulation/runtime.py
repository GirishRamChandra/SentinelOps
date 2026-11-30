"""Fixture loading, scoped diagnostics and in-memory recovery transitions."""

import hashlib
from dataclasses import dataclass
from typing import Literal

from pydantic import Field, TypeAdapter

from sentinelops.simulation.schemas import Service, ServiceState, Snapshot, StateFlag
from sentinelops.tools.contracts import (
    Contract,
    DiagnosticRequest,
    Evidence,
    MetricAnalysis,
    RecoveryAction,
    RecoveryPreview,
    RecoveryPreviewResult,
    SecurityCorrelation,
)

METRICS = {
    "latency_ms": "latency",
    "error_rate": "errors",
    "cpu_pct": "cpu",
    "memory_pct": "memory",
    "queue_depth": "queue",
}


def load_snapshot(payload: bytes) -> Snapshot:
    return Snapshot.model_validate_json(payload)


class FixtureDiagnostics:
    def __init__(self, snapshot: Snapshot):
        self.snapshot = snapshot

    def query(self, request: DiagnosticRequest) -> tuple[Evidence, ...]:
        request = TypeAdapter(DiagnosticRequest).validate_python(request)
        TypeAdapter(Service).validate_python(request.service)
        matches = []
        for row in self.snapshot.records:
            if row.source != request.kind or row.service != request.service:
                continue
            if not request.start <= row.observed_at < request.end:
                continue
            if (
                request.kind == "logs"
                and request.contains.casefold()
                not in (row.observation + row.attributes.model_dump_json()).casefold()
            ):
                continue
            if isinstance(request, MetricAnalysis) and METRICS[request.metric] != row.evidence_type:
                continue
            if isinstance(request, SecurityCorrelation) and request.event_type != (
                row.attributes.event_type
            ):
                continue
            attributes = row.attributes.model_dump_json(exclude_none=True)
            matches.append(
                Evidence(
                    evidence_id=row.evidence_id,
                    source=row.source,
                    observed_at=row.observed_at,
                    service=row.service,
                    observation=f"{row.observation} {attributes}",
                )
            )
        return tuple(matches[-request.limit :])


@dataclass(frozen=True)
class ActionRule:
    flag: StateFlag
    value: bool
    side_effect: str


RULES = {
    "suspend_account": ActionRule("account_enabled", False, "Blocks future sign-ins"),
    "revoke_sessions": ActionRule("sessions_active", False, "Ends active sessions"),
    "isolate_service": ActionRule("connected", False, "Removes dependency connectivity"),
    "restore_previous_config": ActionRule("config_valid", True, "Restores prior settings"),
    "rollback_release": ActionRule("release_healthy", True, "Removes current release"),
    "restart_service": ActionRule("process_healthy", True, "Briefly interrupts service"),
    "correct_access_policy": ActionRule("policy_valid", True, "Changes permission decisions"),
    "restore_service_capacity": ActionRule("capacity_normal", True, "Changes capacity"),
}


class ActionResult(Contract):
    action: RecoveryAction
    status: Literal["applied", "failed", "rejected"]
    detail: str


class Transition(Contract):
    services: tuple[ServiceState, ...]
    outcomes: tuple[ActionResult, ...]
    status: Literal["applied", "partial", "failed", "rejected"]


class ExecutionRequest(Contract):
    plan: RecoveryPreview
    plan_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    approval_reference: str = Field(min_length=1, max_length=100)


def plan_digest(plan: RecoveryPreview) -> str:
    exclude = set() if plan.dependencies else {"dependencies"}
    return hashlib.sha256(plan.model_dump_json(exclude=exclude).encode()).hexdigest()


class FixtureRecovery:
    """Disposable simulation used by diagnostics and the durable approval gateway."""

    def __init__(self, snapshot: Snapshot):
        self.snapshot = snapshot
        self.services = snapshot.services
        self.revision = 0

    @property
    def snapshot_id(self) -> str:
        return f"{self.snapshot.snapshot_id}:{self.revision}"

    def _transition(self, plan: RecoveryPreview, *, stop_unsafe: bool = False) -> Transition:
        if plan.snapshot_id != self.snapshot_id:
            raise ValueError("stale snapshot")
        services = {state.service: state for state in self.services}
        outcomes = []
        for index, action in enumerate(plan.actions):
            parents = plan.dependencies[index] if plan.dependencies else ()
            if any(outcomes[parent - 1].status != "applied" for parent in parents):
                outcomes.append(
                    ActionResult(
                        action=action,
                        status="rejected",
                        detail="required earlier action did not apply",
                    )
                )
                continue
            if stop_unsafe:
                upstream = {action.service}
                for _ in services:
                    upstream.update(
                        peer
                        for target in tuple(upstream)
                        if target in services
                        for peer in services[target].dependencies
                    )
                if any(
                    item.status != "applied" and item.action.service in upstream
                    for item in outcomes
                ):
                    outcomes.append(
                        ActionResult(
                            action=action,
                            status="rejected",
                            detail="earlier failure affects this service or an upstream dependency",
                        )
                    )
                    continue
            rule = RULES[action.kind]
            state = services.get(action.service)
            if state is None or (action.kind == "isolate_service" and state.critical):
                status, detail = "rejected", "target outside permitted scope"
            elif action.kind in {"suspend_account", "revoke_sessions"} and state.service != "auth":
                status, detail = "rejected", "identity operations require auth scope"
            elif getattr(state, rule.flag) == rule.value:
                status, detail = "rejected", "requested postcondition already holds"
            elif action.kind in {"rollback_release", "restore_previous_config"} and (
                not state.backup_available
            ):
                status, detail = "failed", "prior artifact unavailable"
            elif action.kind == "restart_service" and not state.restart_available:
                status, detail = "failed", "restart did not complete"
            else:
                state = state.model_copy(update={rule.flag: rule.value})
                services[state.service] = state
                status = "applied"
                detail = f"Verified {rule.flag}={rule.value}. {rule.side_effect}."
            outcomes.append(ActionResult(action=action, status=status, detail=detail))
        applied = sum(row.status == "applied" for row in outcomes)
        if applied == len(outcomes):
            status = "applied"
        elif applied:
            status = "partial"
        elif any(row.status == "failed" for row in outcomes):
            status = "failed"
        else:
            status = "rejected"
        return Transition(
            services=tuple(services.values()), outcomes=tuple(outcomes), status=status
        )

    def preview_transition(
        self, request: RecoveryPreview, *, stop_unsafe: bool = False
    ) -> Transition:
        return self._transition(request, stop_unsafe=stop_unsafe)

    def preview(self, request: RecoveryPreview) -> RecoveryPreviewResult:
        result = self.preview_transition(request)
        return RecoveryPreviewResult(
            snapshot_id=request.snapshot_id,
            checked_at=self.snapshot.alert_at,
            passed=result.status == "applied",
            checks=tuple(f"{row.status}: {row.detail}" for row in result.outcomes),
        )

    def execute(self, request: ExecutionRequest) -> Transition:
        """The legacy execution envelope cannot grant human authorization."""
        raise PermissionError("Recovery execution requires the durable human approval gateway.")
