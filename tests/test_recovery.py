from pathlib import Path

import pytest
from pydantic import ValidationError

from sentinelops.simulation.runtime import (
    ExecutionRequest,
    FixtureRecovery,
    load_snapshot,
    plan_digest,
)
from sentinelops.tools.contracts import RecoveryAction, RecoveryPreview

DATA = Path(__file__).resolve().parents[1] / "data/runtime"


@pytest.fixture
def simulator():
    for file in sorted(DATA.glob("*.json")):
        snapshot = load_snapshot(file.read_bytes())
        if any(not state.release_healthy for state in snapshot.services):
            return FixtureRecovery(snapshot)
    pytest.fail("No release fixture found")


def build_plan(simulator, *actions):
    return RecoveryPreview(snapshot_id=simulator.snapshot_id, actions=actions)


def envelope(plan):
    return ExecutionRequest(plan=plan, plan_digest=plan_digest(plan), approval_reference="test")


def rollback(simulator):
    service = next(row.service for row in simulator.services if not row.release_healthy)
    return RecoveryAction(kind="rollback_release", service=service)


def test_preview_is_deterministic_and_does_not_mutate(simulator):
    plan = build_plan(simulator, rollback(simulator))
    before = simulator.services
    preview = simulator.preview(plan)
    assert preview.passed
    assert preview == simulator.preview(plan)
    assert simulator.services == before
    assert simulator.revision == 0


def test_legacy_execution_envelope_cannot_authorize_mutation(simulator):
    plan = build_plan(simulator, rollback(simulator))
    request = envelope(plan)
    initial = simulator.services
    with pytest.raises(PermissionError, match="human approval"):
        simulator.execute(request)
    assert simulator.services == initial
    assert simulator.revision == 0
    stale = plan.model_copy(update={"snapshot_id": "stale"})
    with pytest.raises(ValueError, match="stale"):
        simulator.preview_transition(stale)


def test_scope_rejection_and_unsupported_action(simulator):
    with pytest.raises(ValidationError):
        RecoveryAction(kind="shell", service="gateway")
    for action in (
        RecoveryAction(kind="isolate_service", service="database"),
        RecoveryAction(kind="rollback_release", service="outside"),
        RecoveryAction(kind="suspend_account", service="worker"),
    ):
        result = simulator.preview_transition(build_plan(simulator, action))
        assert result.status == "rejected"
        assert simulator.revision == 0


def test_partial_and_failed_recovery(simulator):
    revert = rollback(simulator)
    target = next(state for state in simulator.services if state.service != revert.service)
    states = tuple(
        state.model_copy(update={"process_healthy": False, "restart_available": False})
        if state == target
        else state
        for state in simulator.services
    )
    simulator = FixtureRecovery(simulator.snapshot.model_copy(update={"services": states}))
    restart = RecoveryAction(kind="restart_service", service=target.service)
    failed = simulator.preview_transition(build_plan(simulator, restart))
    assert failed.status == "failed"
    assert simulator.revision == 0
    plan = build_plan(simulator, revert, restart)
    assert not simulator.preview(plan).passed
    partial = simulator.preview_transition(plan)
    assert partial.status == "partial"
    assert [row.status for row in partial.outcomes] == ["applied", "failed"]
    assert simulator.revision == 0
