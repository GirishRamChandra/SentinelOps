"""Typed state for runnable investigations; contains only runtime data."""

from typing import Literal, TypedDict

from pydantic import Field

from sentinelops.agents.decisions import Candidate, IndependentReview, RecoveryDecision
from sentinelops.orchestration.recovery_plan import RecoveryPlan
from sentinelops.orchestration.state import Alert
from sentinelops.simulation.schemas import Record
from sentinelops.tools.contracts import Contract
from sentinelops.tools.diagnostic_models import ScenarioID, ToolResponse

type Stage = Literal[
    "initialize", "investigate", "diagnostic", "verify", "recover", "preview", "finalize"
]
type Status = Literal["running", "diagnosed", "abstained", "failed"]


class Limits(Contract):
    investigation_rounds: int = Field(default=6, ge=1, le=30)
    tool_calls: int = Field(default=12, ge=1, le=50)
    verification_cycles: int = Field(default=3, ge=1, le=20)
    min_diagnostic_reads: int = Field(default=2, ge=1, le=3)
    model_calls: int = Field(default=12, ge=1, le=60)
    time_seconds: float = Field(default=120, gt=0, le=600)
    model_timeout: float = Field(default=40, gt=0, le=120)
    retries: int = Field(default=1, ge=0, le=2)
    identical_requests: int = Field(default=1, ge=1, le=5)


class ModelCall(Contract):
    invocation_id: str
    stage: Stage
    model: str
    duration_ms: float = Field(ge=0)
    status: Literal["valid", "invalid_output", "timeout", "provider_error"]
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    error: str | None = None


class RunState(Contract):
    alert: Alert
    scenario_id: ScenarioID
    stage: Stage = "initialize"
    status: Status = "running"
    evidence: tuple[Record, ...] = ()
    candidates: tuple[Candidate, ...] = ()
    reviews: tuple[IndependentReview, ...] = ()
    verified: Candidate | None = None
    candidate_recovery: RecoveryDecision | None = None
    recovery_preview: ToolResponse | None = None
    recovery_plan: RecoveryPlan | None = None
    tool_history: tuple[ToolResponse, ...] = ()
    model_calls: tuple[ModelCall, ...] = ()
    investigation_rounds: int = 0
    verification_cycles: int = 0
    tool_attempts: int = 0
    warnings: tuple[str, ...] = ()
    termination_reason: str | None = None


class GraphState(TypedDict):
    run: RunState
