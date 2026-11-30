"""Closed model decision schemas for each investigation role."""

from functools import lru_cache
from typing import Annotated, Literal, get_args

from pydantic import Field, create_model, model_validator

from sentinelops.orchestration.state import Hypothesis
from sentinelops.simulation.schemas import Service
from sentinelops.tools.contracts import Contract
from sentinelops.tools.diagnostic_models import PreviewAction

type EvidenceID = Annotated[str, Field(pattern=r"^[0-9a-f]{24}$")]
type EvidenceIDs = Annotated[tuple[EvidenceID, ...], Field(max_length=8)]
type Summary = Annotated[str, Field(min_length=1, max_length=500)]


class ToolSelection(Contract):
    name: Literal[
        "log_search",
        "metric_analysis",
        "deployment_history",
        "dependency_inspection",
        "security_event_correlation",
    ]
    service: Service
    lookback_minutes: int = Field(default=60, ge=1, le=1_439)
    limit: int = Field(default=6, ge=1, le=8)
    offset: int = Field(default=0, ge=0, le=100)
    keyword: str | None = Field(default=None, max_length=120)
    metric: (
        Literal[
            "cpu_pct", "memory_pct", "latency_ms", "request_volume", "error_rate", "queue_depth"
        ]
        | None
    ) = None
    event_type: (
        Literal[
            "application_log",
            "authentication_log",
            "security_alert",
            "authentication",
            "authorization",
            "policy_change",
            "network",
        ]
        | None
    ) = None


class Candidate(Hypothesis):
    cause: Summary
    evidence_ids: Annotated[EvidenceIDs, Field(min_length=1)]
    contrary_ids: EvidenceIDs = ()

    @model_validator(mode="after")
    def disjoint(self) -> "Candidate":
        if set(self.evidence_ids) & set(self.contrary_ids):
            raise ValueError("support and contradiction must be distinct")
        return self


class InvestigationDecision(Contract):
    choice: Literal["tool", "hypotheses", "abstain"]
    summary: Summary
    tool: ToolSelection | None = None
    candidates: tuple[Candidate, ...] = Field(default=(), max_length=3)

    @model_validator(mode="after")
    def validate_choice(self) -> "InvestigationDecision":
        if (self.tool is not None) != (self.choice == "tool"):
            raise ValueError("tool choice mismatch")
        if bool(self.candidates) != (self.choice == "hypotheses"):
            raise ValueError("hypothesis choice mismatch")
        return self


class InitialToolDecision(InvestigationDecision):
    choice: Literal["tool"]
    tool: ToolSelection
    candidates: tuple[()] = ()


@lru_cache(maxsize=5)
def corroboration_schema(previous_tool: str) -> type[InitialToolDecision]:
    names = get_args(ToolSelection.model_fields["name"].annotation)
    remaining = tuple(name for name in names if name != previous_tool)
    selection = create_model(
        "CorroborationSelection", __base__=ToolSelection, name=(Literal[*remaining], ...)
    )
    return create_model(
        "CorroborationDecision", __base__=InitialToolDecision, tool=(selection, ...)
    )


class NoEvidenceDecision(InvestigationDecision):
    choice: Literal["tool", "abstain"]
    candidates: tuple[()] = ()


class IndependentReview(Contract):
    outcome: Literal["supported", "contradicted", "insufficient_evidence", "further_investigation"]
    summary: Summary
    candidate_index: int | None = Field(default=None, ge=0, le=2)
    supporting_ids: EvidenceIDs = ()
    contradictory_ids: EvidenceIDs = ()
    follow_up: ToolSelection | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> "IndependentReview":
        targeted = self.outcome in {"supported", "contradicted"}
        if targeted != (self.candidate_index is not None):
            raise ValueError("candidate reference mismatch")
        if self.outcome == "supported" and not self.supporting_ids:
            raise ValueError("support is required")
        if self.outcome == "contradicted" and not self.contradictory_ids:
            raise ValueError("contradictory evidence is required")
        if (self.follow_up is not None) != (self.outcome == "further_investigation"):
            raise ValueError("follow-up choice mismatch")
        if set(self.supporting_ids) & set(self.contradictory_ids):
            raise ValueError("support and contradiction must be distinct")
        return self


class ProposedAction(Contract):
    action: PreviewAction
    evidence_ids: Annotated[EvidenceIDs, Field(min_length=1)]
    justification: Summary
    prerequisites: Summary
    possible_side_effects: Summary
    depends_on: tuple[Annotated[int, Field(ge=1, le=5)], ...] = Field(default=(), max_length=4)
    rollback: Summary | None = None


class RecoveryDecision(Contract):
    summary: Summary
    actions: tuple[ProposedAction, ...] = Field(default=(), max_length=5)
