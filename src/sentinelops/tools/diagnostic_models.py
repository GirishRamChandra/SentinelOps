"""Contracts for the scenario-bound agent tool interface."""

from datetime import timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from sentinelops.simulation.schemas import Record, Service, StateFlag
from sentinelops.tools.contracts import (
    Contract,
    DiagnosticQuery,
    RecoveryAction,
    StepDependencies,
    validate_dependencies,
)

type Status = Literal[
    "success", "empty", "invalid_arguments", "permission_denied", "internal_error"
]
type Severity = Literal["low", "medium", "high", "critical", "unknown"]
type ScenarioID = Annotated[str, Field(pattern=r"^[0-9a-f]{24}$")]


class ScopedInput(Contract):
    scenario_id: ScenarioID | None = None


class Window(ScopedInput, DiagnosticQuery):
    service: Service
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=10_000)

    @model_validator(mode="after")
    def bound_window(self) -> "Window":
        if self.end - self.start > timedelta(days=1):
            raise ValueError("query window exceeds one day")
        return self


class LogsInput(Window):
    keyword: str = Field(default="", max_length=120)
    severity: Severity | None = None
    event_type: (
        Literal[
            "application_log",
            "authentication_log",
            "security_alert",
            "authentication",
            "authorization",
            "policy_change",
        ]
        | None
    ) = None


class MetricsInput(Window):
    metric: Literal[
        "cpu_pct", "memory_pct", "latency_ms", "request_volume", "error_rate", "queue_depth"
    ]


class DeploymentInput(Window):
    symptom_at: AwareDatetime | None = None


class DependencyInput(Window):
    pass


class SecurityInput(Window):
    event_type: (
        Literal["authentication", "authorization", "policy_change", "network", "security_alert"]
        | None
    ) = None
    subject: str | None = Field(default=None, min_length=1, max_length=80)
    bucket_minutes: int = Field(default=10, ge=1, le=60)


class PreviewAction(RecoveryAction):
    service: Service


class PreviewInput(ScopedInput):
    actions: tuple[PreviewAction, ...] = Field(min_length=1, max_length=5)
    dependencies: StepDependencies = Field(default=(), max_length=5)

    @model_validator(mode="after")
    def ordered(self) -> "PreviewInput":
        validate_dependencies(self.actions, self.dependencies)
        return self


class Page(Contract):
    offset: int
    total: int
    next_offset: int | None = None
    truncated: bool


class LogObservation(Contract):
    record: Record
    severity: Severity = "unknown"
    untrusted: Literal[True] = True


class MetricObservation(Contract):
    record: Record
    baseline_mean: float | None = None
    deviation: float | None = None
    anomalous: bool | None = None


class Statistics(Contract):
    count: int
    mean: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    sample_stdev: float | None = None


class DeploymentObservation(Contract):
    record: Record
    seconds_before_symptom: float


class DependencyObservation(Contract):
    record: Record
    upstream: Service
    downstream: Service


class HealthObservation(Contract):
    observed_at: AwareDatetime
    service: Service
    process_healthy: bool
    connected: bool


class SecurityObservation(Contract):
    record: Record
    bucket_start: AwareDatetime
    subject: str | None = None
    perspective: Literal["signal", "cross_check", "context"]


class RecoveryObservation(Contract):
    action: RecoveryAction
    outcome: Literal["applied", "failed", "rejected"]
    detail: str
    expected_field: StateFlag
    expected_value: bool
    potential_side_effect: str


type Observation = (
    LogObservation
    | MetricObservation
    | DeploymentObservation
    | DependencyObservation
    | SecurityObservation
    | RecoveryObservation
)


class AnomalyWindow(Contract):
    first_sample_at: AwareDatetime
    last_sample_at: AwareDatetime
    evidence_ids: tuple[str, ...]


class SecurityGroup(Contract):
    service: Service
    subject: str | None = None
    bucket_start: AwareDatetime
    signal_ids: tuple[str, ...]
    cross_check_ids: tuple[str, ...]
    context_ids: tuple[str, ...]


class ToolResponse(Contract):
    tool: str
    invocation_id: str
    scenario_id: ScenarioID
    status: Status
    evidence_ids: tuple[str, ...] = ()
    observations: tuple[Observation, ...] = ()
    count: int = 0
    latency_ms: float = Field(ge=0)
    warnings: tuple[str, ...] = ()
    error: str | None = None
    page: Page | None = None
    statistics: Statistics | None = None
    baseline: Statistics | None = None
    anomaly_windows: tuple[AnomalyWindow, ...] = ()
    security_groups: tuple[SecurityGroup, ...] = ()
    upstream: tuple[Service, ...] = ()
    downstream: tuple[Service, ...] = ()
    potentially_affected: tuple[Service, ...] = ()
    observed_health: tuple[HealthObservation, ...] = ()
    recovery_status: Literal["applied", "partial", "failed", "rejected"] | None = None

    @model_validator(mode="after")
    def consistent_result(self) -> "ToolResponse":
        if self.count != len(self.observations) or len(set(self.evidence_ids)) != len(
            self.evidence_ids
        ):
            raise ValueError("inconsistent tool result metadata")
        return self
