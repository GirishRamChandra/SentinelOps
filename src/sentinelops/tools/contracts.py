"""Typed requests and evidence records for synthetic diagnostics."""

from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DiagnosticQuery(Contract):
    service: str = Field(min_length=1, max_length=80)
    start: AwareDatetime
    end: AwareDatetime
    limit: int = Field(default=25, ge=1, le=100)

    @model_validator(mode="after")
    def validate_window(self) -> "DiagnosticQuery":
        if self.end <= self.start:
            raise ValueError("end must follow start")
        return self


class LogSearch(DiagnosticQuery):
    kind: Literal["logs"] = "logs"
    contains: str = Field(default="", max_length=120)


class MetricAnalysis(DiagnosticQuery):
    kind: Literal["metrics"] = "metrics"
    metric: Literal["latency_ms", "error_rate", "cpu_pct", "memory_pct", "queue_depth"]


class DeploymentHistory(DiagnosticQuery):
    kind: Literal["deployments"] = "deployments"


class DependencyInspection(DiagnosticQuery):
    kind: Literal["dependencies"] = "dependencies"


class SecurityCorrelation(DiagnosticQuery):
    kind: Literal["security_events"] = "security_events"
    event_type: Literal["authentication", "authorization", "policy_change"]


type DiagnosticRequest = Annotated[
    LogSearch | MetricAnalysis | DeploymentHistory | DependencyInspection | SecurityCorrelation,
    Field(discriminator="kind"),
]


class Evidence(Contract):
    evidence_id: str = Field(min_length=1)
    source: Literal["logs", "metrics", "deployments", "dependencies", "security_events"]
    observed_at: AwareDatetime
    service: str
    observation: str = Field(max_length=2_000)


class RecoveryAction(Contract):
    kind: Literal[
        "restore_previous_config",
        "rollback_release",
        "restore_service_capacity",
        "suspend_account",
        "revoke_sessions",
        "isolate_service",
        "restart_service",
        "correct_access_policy",
    ]
    service: str = Field(min_length=1, max_length=80)


type StepDependencies = tuple[tuple[Annotated[int, Field(ge=1, le=5)], ...], ...]


def validate_dependencies(actions: tuple, dependencies: StepDependencies) -> None:
    if dependencies and len(dependencies) != len(actions):
        raise ValueError("dependencies must align with actions")
    for index, parents in enumerate(dependencies, 1):
        if len(set(parents)) != len(parents) or any(not 1 <= parent < index for parent in parents):
            raise ValueError("dependencies must reference distinct earlier actions")


class RecoveryPreview(Contract):
    snapshot_id: str = Field(min_length=1)
    actions: tuple[RecoveryAction, ...] = Field(min_length=1, max_length=5)
    dependencies: StepDependencies = Field(default=(), max_length=5)

    @model_validator(mode="after")
    def ordered(self) -> "RecoveryPreview":
        validate_dependencies(self.actions, self.dependencies)
        return self


class RecoveryPreviewResult(Contract):
    snapshot_id: str
    checked_at: datetime
    passed: bool
    checks: tuple[str, ...] = Field(min_length=1)


class Diagnostics(Protocol):
    """Read-only interface bound by the application to one synthetic snapshot."""

    def query(self, request: DiagnosticRequest) -> tuple[Evidence, ...]: ...


class RecoverySimulator(Protocol):
    """Evaluate preconditions and effects against a disposable snapshot copy."""

    def preview(self, request: RecoveryPreview) -> RecoveryPreviewResult: ...
