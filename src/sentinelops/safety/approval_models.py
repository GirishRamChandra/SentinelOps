"""Approval artifacts for trusted operator and synthetic recovery boundaries."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, SecretStr

from sentinelops.orchestration.recovery_plan import RecoveryPlan
from sentinelops.simulation.runtime import Transition
from sentinelops.simulation.schemas import Record, ServiceState
from sentinelops.tools.contracts import Contract

type Identifier = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
type Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
type Status = Literal[
    "pending",
    "approved",
    "rejected",
    "expired",
    "cancelled",
    "executed",
    "execution_failed",
    "partial_recovery",
]


class Binding(Contract):
    session_id: Identifier
    run_id: Identifier
    scenario_id: str = Field(pattern=r"^[a-f0-9]{24}$")
    revision: int = Field(ge=0)
    plan_fingerprint: Fingerprint
    state_fingerprint: Fingerprint


class Operator(Contract):
    identifier: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    role: Literal["human_operator", "agent"]
    credential: SecretStr = Field(exclude=True)


class ApprovalRequest(Contract):
    binding: Binding
    expires_at: AwareDatetime
    plan: RecoveryPlan
    evidence: tuple[Record, ...]
    preview: Transition
    risks: tuple[str, ...]


class Decision(Contract):
    binding: Binding
    outcome: Literal["approved", "rejected", "cancelled"]


class StateObservation(Contract):
    evidence_id: str
    phase: Literal["before", "after"]
    observed_at: AwareDatetime
    state: ServiceState


class Verification(Contract):
    outcome: Literal["complete", "partial", "unsuccessful"]
    symptoms: tuple[str, ...]
    unresolved_risks: tuple[str, ...]
    evidence: tuple[StateObservation, ...]


class ExecutionResult(Contract):
    binding: Binding
    status: Literal["executed", "partial_recovery", "execution_failed"]
    approved_by: str
    revision: int
    transition: Transition
    verification: Verification


class SessionView(Contract):
    request: ApprovalRequest
    status: Status
    revision: int
    services: tuple[ServiceState, ...]
    approved_by: str | None = None
    result: ExecutionResult | None = None
