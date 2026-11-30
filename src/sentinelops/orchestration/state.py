"""Foundation contracts for state shared across future graph nodes."""

from typing import Literal

from pydantic import Field

from sentinelops.tools.contracts import Contract, DiagnosticRequest, Evidence, RecoveryPreview

type Severity = Literal["low", "medium", "high", "critical", "unknown"]


class Alert(Contract):
    run_id: str = Field(min_length=1)
    service: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=2_000)


class Hypothesis(Contract):
    cause: str = Field(min_length=1)
    incident_class: Literal["availability", "performance", "security", "benign", "unknown"]
    severity: Severity
    evidence_ids: tuple[str, ...] = Field(min_length=1)


class VerificationDecision(Contract):
    outcome: Literal["accept", "investigate", "abstain"]
    summary: str = Field(min_length=1, max_length=1_000)
    supporting_ids: tuple[str, ...] = ()
    contradicting_ids: tuple[str, ...] = ()
    follow_up: DiagnosticRequest | None = None


class InvestigationState(Contract):
    alert: Alert
    evidence: tuple[Evidence, ...] = ()
    hypothesis: Hypothesis | None = None
    verification: VerificationDecision | None = None
    recovery_preview: RecoveryPreview | None = None
    rounds_used: int = Field(default=0, ge=0)
    calls_used: int = Field(default=0, ge=0)
    status: Literal[
        "investigating",
        "verifying",
        "planning",
        "awaiting_approval",
        "abstained",
        "diagnosed",
        "rejected",
        "simulated",
        "failed",
    ] = "investigating"
