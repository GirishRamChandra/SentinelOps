"""Evaluator-only labels. Runtime modules do not import this package."""

from typing import Literal

from pydantic import Field, model_validator

from sentinelops.simulation.schemas import Service, StateFlag
from sentinelops.tools.contracts import Contract, RecoveryAction


class SuccessCondition(Contract):
    service: Service
    flag: StateFlag
    value: bool


class Annotation(Contract):
    snapshot_id: str
    split: Literal["development", "held_out"]
    template: str
    family: str
    category: str
    root_cause: str
    severity: Literal["low", "medium", "high", "critical"]
    complexity: Literal["straightforward", "multi_stage", "misleading", "insufficient"]
    relevant_ids: tuple[str, ...]
    supporting_ids: tuple[str, ...]
    contradictory_ids: tuple[str, ...]
    expected_recovery: tuple[RecoveryAction, ...]
    invalid_recovery: tuple[RecoveryAction, ...] = Field(min_length=1)
    abstain: bool
    success_conditions: tuple[SuccessCondition, ...]

    @model_validator(mode="after")
    def check_labels(self) -> "Annotation":
        support = set(self.supporting_ids)
        contradict = set(self.contradictory_ids)
        if support & contradict or support | contradict != set(self.relevant_ids):
            raise ValueError("inconsistent evidence labels")
        if self.abstain and (self.expected_recovery or self.success_conditions):
            raise ValueError("abstention cannot prescribe recovery")
        return self
