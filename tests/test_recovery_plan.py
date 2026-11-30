from pathlib import Path

import pytest
from pydantic import ValidationError

from sentinelops.agents.decisions import Candidate, RecoveryDecision
from sentinelops.orchestration.recovery_plan import validate_plan
from sentinelops.simulation.runtime import FixtureRecovery, load_snapshot
from sentinelops.tools.contracts import RecoveryPreview

PATH = Path(__file__).resolve().parents[1] / "data/runtime/0df2f0960a4462d6bb157228.json"


@pytest.fixture
def inputs():
    snapshot = load_snapshot(PATH.read_bytes())
    record = next(row for row in snapshot.records if row.attributes.code == "observation")
    diagnosis = Candidate(
        cause="Cache process unavailable",
        incident_class="availability",
        severity="medium",
        evidence_ids=(record.evidence_id,),
    )
    return snapshot, diagnosis, (record.evidence_id,), (record,)


def proposal(evidence_id, *steps):
    return RecoveryDecision.model_validate(
        {
            "summary": "Candidate remedy",
            "actions": [
                {
                    "action": {"kind": kind, "service": service},
                    "evidence_ids": [evidence_id],
                    "justification": "Grounded service observation",
                    "prerequisites": "Check target state",
                    "possible_side_effects": "Interruption",
                    "depends_on": dependencies,
                }
                for kind, service, dependencies in steps
            ],
        }
    )


def test_valid_plan_and_programmatic_fields(inputs):
    plan = validate_plan(*inputs, proposal(inputs[2][0], ("restart_service", "cache", [])))
    assert plan.validation.status == "valid"
    assert plan.affected_services == ("cache",)
    assert plan.expected_effects == ("cache.process_healthy=true",)
    assert plan.verification_steps and not plan.current_state[0].process_healthy


@pytest.mark.parametrize(
    ("steps", "fragment"),
    [
        ([("restart_service", "cache", []), ("restart_service", "cache", [])], "duplicate"),
        ([("restart_service", "cache", [2])], "earlier"),
        ([("restart_service", "cache", []), ("isolate_service", "cache", [])], "conflicts"),
        ([("isolate_service", "database", [])], "forbidden"),
        ([("restore_service_capacity", "cache", [])], "already holds"),
    ],
)
def test_invalid_plans(inputs, steps, fragment):
    plan = validate_plan(*inputs, proposal(inputs[2][0], *steps))
    assert plan.validation.status == "invalid"
    assert any(fragment in issue for issue in plan.validation.issues)


def test_bad_services_and_unauthorized_execution_schema(inputs):
    with pytest.raises(ValidationError):
        proposal(inputs[2][0], ("restart_service", "external", []))
    with pytest.raises(ValidationError):
        proposal(inputs[2][0], ("execute", "cache", []))


def test_missing_artifact_rejected(inputs):
    snapshot, *review = inputs
    states = tuple(
        state.model_copy(update={"release_healthy": False, "backup_available": False})
        if state.service == "cache"
        else state
        for state in snapshot.services
    )
    plan = validate_plan(
        snapshot.model_copy(update={"services": states}),
        *review,
        proposal(inputs[2][0], ("rollback_release", "cache", [])),
    )
    assert plan.validation.status == "invalid"
    assert any("artifact" in issue for issue in plan.validation.issues)


def test_cross_service_or_missing_citation_insufficient_support(inputs):
    snapshot, diagnosis, support, records = inputs
    plan = validate_plan(
        snapshot,
        diagnosis,
        support,
        records,
        proposal("0" * 24, ("restart_service", "cache", [])),
    )
    assert plan.validation.status == "insufficient_support"


def test_isolated_sequential_preview_with_partial_failure(inputs, monkeypatch):
    snapshot, *review = inputs
    states = tuple(
        state.model_copy(update={"capacity_normal": False, "restart_available": False})
        if state.service == "cache"
        else state
        for state in snapshot.services
    )
    snapshot = snapshot.model_copy(update={"services": states})
    decision = proposal(
        inputs[2][0],
        ("restore_service_capacity", "cache", []),
        ("restart_service", "cache", [1]),
    )
    plan = validate_plan(snapshot, *review, decision)
    assert plan.validation.status == "valid"
    monkeypatch.setattr(FixtureRecovery, "execute", lambda *_: pytest.fail("Execution forbidden"))
    simulator = FixtureRecovery(snapshot)
    preview = simulator.preview_transition(
        RecoveryPreview(
            snapshot_id=simulator.snapshot_id,
            actions=tuple(item.action for item in decision.actions),
        )
    )
    assert preview.status == "partial"
    assert [item.status for item in preview.outcomes] == ["applied", "failed"]
    assert simulator.revision == 0 and simulator.services == states
    assert next(item for item in preview.services if item.service == "cache").capacity_normal


def test_failed_prerequisite_prevents_dependent_preview(inputs):
    snapshot, *_ = inputs
    states = tuple(
        state.model_copy(update={"capacity_normal": False, "restart_available": False})
        if state.service == "cache"
        else state
        for state in snapshot.services
    )
    snapshot = snapshot.model_copy(update={"services": states})
    decision = proposal(
        inputs[2][0],
        ("restart_service", "cache", []),
        ("restore_service_capacity", "cache", [1]),
    )
    simulator = FixtureRecovery(snapshot)
    preview = simulator.preview_transition(
        RecoveryPreview(
            snapshot_id=simulator.snapshot_id,
            actions=tuple(item.action for item in decision.actions),
            dependencies=((), (1,)),
        )
    )
    assert [row.status for row in preview.outcomes] == ["failed", "rejected"]
    assert "earlier action" in preview.outcomes[1].detail
    assert simulator.services == states and simulator.revision == 0
