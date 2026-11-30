import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from pydantic import ValidationError

from sentinelops.orchestration.workflow_state import RunState
from sentinelops.safety.approval import RecoveryApproval, SafetyDenied
from sentinelops.safety.approval_models import ApprovalRequest, Decision, Operator
from sentinelops.simulation.runtime import load_snapshot

ROOT = Path(__file__).resolve().parents[1]
SECRET = "synthetic-test-reviewer-capability"


@pytest.fixture
def setup(tmp_path):
    artifact = json.loads((ROOT / "reports/task_05_development_traces.json").read_bytes())
    run = RunState.model_validate(artifact["runs"]["straightforward"]["report"])
    snapshot = load_snapshot((ROOT / "data/runtime" / f"{run.scenario_id}.json").read_bytes())
    now = [datetime(2026, 11, 29, tzinfo=UTC)]
    service = RecoveryApproval(tmp_path / "audit.sqlite", SECRET, clock=lambda: now[0])
    operator = Operator(identifier="reviewer", role="human_operator", credential=SECRET)
    return service, operator, snapshot, run, now


def approve(service, request, operator, outcome="approved"):
    return service.resume(Decision(binding=request.binding, outcome=outcome), operator)


def states(service, request):
    with closing(sqlite3.connect(service.database)) as db:
        row = db.execute(
            "SELECT services FROM recovery_sessions WHERE session_id=?",
            (request.binding.session_id,),
        ).fetchone()
    return json.loads(row[0])


def test_persistent_interrupt_explicit_approval_and_diagnostic_verification(setup):
    service, operator, snapshot, run, now = setup
    request = service.prepare(snapshot, run)
    initial = states(service, request)
    assert service.status(request.binding, operator).status == "pending"
    assert request.preview.status == "applied" and request.evidence
    restored = RecoveryApproval(service.database, SECRET, clock=lambda: now[0])
    result = approve(restored, request, operator)
    assert result.status == "executed" and result.revision == 1
    assert result.result.verification.outcome == "complete"
    observed = {
        (item.phase, item.state.service): item.state for item in result.result.verification.evidence
    }
    assert not observed["before", "cache"].process_healthy
    assert observed["after", "cache"].process_healthy
    assert states(service, request) != initial
    assert not next(item for item in snapshot.services if item.service == "cache").process_healthy
    audit = restored.timeline(request.binding, operator)
    assert [event["event"] for event in audit] == [
        "approval_requested",
        "approval_approved",
        "execution_finished",
        "post_recovery_verified",
    ]
    assert all(event["payload"]["trace_id"] == run.alert.run_id for event in audit)
    assert SECRET not in json.dumps(audit)


@pytest.mark.parametrize("decision", ["rejected", "cancelled"])
def test_negative_human_decisions_preserve_state(setup, decision):
    service, operator, snapshot, run, _ = setup
    request = service.prepare(snapshot, run)
    initial = states(service, request)
    result = approve(service, request, operator, decision)
    assert result.status == decision and not result.result and result.revision == 0
    assert states(service, request) == initial


def test_expired_approval_preserves_state(setup):
    service, operator, snapshot, run, now = setup
    request = service.prepare(snapshot, run, ttl_seconds=1)
    initial = states(service, request)
    now[0] += timedelta(seconds=1)
    result = approve(service, request, operator)
    assert result.status == "expired" and not result.result
    assert states(service, request) == initial


@pytest.mark.parametrize(
    "change", [{"role": "agent"}, {"credential": "wrong"}, {"identifier": "somebody_else"}]
)
def test_operator_authorization_and_execution_without_approval(setup, change):
    service, operator, snapshot, run, _ = setup
    request = service.prepare(snapshot, run)
    initial = states(service, request)
    hostile = Operator.model_validate(
        {
            "identifier": operator.identifier,
            "role": operator.role,
            "credential": operator.credential,
            **change,
        }
    )
    with pytest.raises(SafetyDenied, match="operator_unauthorized"):
        approve(service, request, hostile)
    with pytest.raises(SafetyDenied, match="explicit_approval_required"):
        service._execute_approved(request.binding)
    assert states(service, request) == initial
    assert service.status(request.binding, operator).status == "pending"


@pytest.mark.parametrize(
    "change",
    [
        {"scenario_id": "1" * 24},
        {"run_id": "2" * 32},
        {"plan_fingerprint": "3" * 64},
        {"revision": 9},
    ],
)
def test_binding_rejects_cross_scenario_session_revision_and_plan(setup, change):
    service, operator, snapshot, run, _ = setup
    request = service.prepare(snapshot, run)
    initial = states(service, request)
    altered = request.model_copy(update={"binding": request.binding.model_copy(update=change)})
    with pytest.raises(SafetyDenied, match="binding_mismatch"):
        approve(service, altered, operator)
    assert states(service, request) == initial


def test_replayed_and_cross_session_approval(setup):
    service, operator, snapshot, run, _ = setup
    first = service.prepare(snapshot, run)
    other = run.model_copy(update={"alert": run.alert.model_copy(update={"run_id": uuid4().hex})})
    second = service.prepare(snapshot, other)
    mixed = first.model_copy(
        update={
            "binding": first.binding.model_copy(
                update={
                    "session_id": second.binding.session_id,
                }
            )
        }
    )
    with pytest.raises(SafetyDenied, match="binding_mismatch"):
        approve(service, mixed, operator)
    approve(service, first, operator)
    with pytest.raises(SafetyDenied, match="approval_replayed"):
        approve(service, first, operator)
    assert service.status(second.binding, operator).status == "pending"


def test_stale_state_and_modified_plan_in_storage_are_rejected(setup):
    service, operator, snapshot, run, _ = setup
    request = service.prepare(snapshot, run)
    with closing(sqlite3.connect(service.database)) as db, db:
        db.execute("UPDATE recovery_sessions SET revision=1")
    with pytest.raises(SafetyDenied, match="stale_simulation_state"):
        approve(service, request, operator)

    proposal = request.plan.proposal.model_copy(update={"summary": "Modified after review."})
    modified = request.model_copy(
        update={
            "plan": request.plan.model_copy(
                update={
                    "proposal": proposal,
                }
            )
        }
    )
    with closing(sqlite3.connect(service.database)) as db, db:
        db.execute(
            "UPDATE recovery_sessions SET revision=0, request=?", (modified.model_dump_json(),)
        )
    with pytest.raises(SafetyDenied, match="plan_modified"):
        approve(service, request, operator)
    assert states(service, request) == [
        state.model_dump(mode="json") for state in snapshot.services
    ]


def test_concurrent_approvals_commit_once(setup):
    service, operator, snapshot, run, _ = setup
    request = service.prepare(snapshot, run)
    barrier = Barrier(2)

    def attempt():
        barrier.wait()
        try:
            return approve(service, request, operator).status
        except SafetyDenied as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt) for _ in range(2)]
        assert sorted(future.result() for future in futures) == ["approval_replayed", "executed"]
    events = service.timeline(request.binding, operator)
    assert sum(item["event"] == "execution_finished" for item in events) == 1
    assert service.status(request.binding, operator).revision == 1


def test_approved_crash_resume_and_tampering_before_execution(setup, monkeypatch):
    service, operator, snapshot, run, now = setup
    request = service.prepare(snapshot, run)

    def crash(_binding):
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(service, "_execute_approved", crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        approve(service, request, operator)
    restarted = RecoveryApproval(service.database, SECRET, clock=lambda: now[0])
    assert restarted.status(request.binding, operator).status == "approved"
    assert restarted.continue_approved(request.binding, operator).status == "executed"


def test_invalid_plan_evidence_and_preview_rejected_before_pending(setup):
    service, _, snapshot, run, _ = setup
    with pytest.raises(SafetyDenied, match="validated_plan_and_preview_required"):
        service.prepare(snapshot, run.model_copy(update={"recovery_preview": None}))
    with pytest.raises(SafetyDenied, match="plan_revalidation_failed"):
        service.prepare(snapshot, run.model_copy(update={"evidence": ()}))
    bad = run.recovery_preview.model_copy(update={"recovery_status": "failed"})
    with pytest.raises(SafetyDenied, match="preview_mismatch"):
        service.prepare(snapshot, run.model_copy(update={"recovery_preview": bad}))
    bad_request = service.prepare(snapshot, run).model_dump(mode="json")
    bad_request["plan"]["proposal"]["actions"][0]["action"]["service"] = "outside"
    with pytest.raises(ValidationError):
        ApprovalRequest.model_validate(bad_request)


def test_missing_prerequisite_prevents_approval(setup):
    service, _, snapshot, run, _ = setup
    action = run.candidate_recovery.actions[0].action.model_copy(
        update={"kind": "rollback_release"}
    )
    step = run.candidate_recovery.actions[0].model_copy(update={"action": action})
    candidate = run.candidate_recovery.model_copy(update={"actions": (step,)})
    plan = run.recovery_plan.model_copy(update={"proposal": candidate})
    services = tuple(
        item.model_copy(update={"backup_available": False, "release_healthy": False})
        if item.service == "cache"
        else item
        for item in snapshot.services
    )
    with pytest.raises(SafetyDenied, match="plan_revalidation_failed"):
        service.prepare(
            snapshot.model_copy(update={"services": services}),
            run.model_copy(update={"candidate_recovery": candidate, "recovery_plan": plan}),
        )


@pytest.mark.parametrize(
    ("restart_available", "capacity_action", "status", "transition_status"),
    [
        (False, True, "partial_recovery", "partial"),
        (False, False, "execution_failed", "failed"),
        (True, False, "partial_recovery", "applied"),
    ],
)
def test_post_recovery_uses_residual_health_not_only_action_success(
    setup,
    restart_available,
    capacity_action,
    status,
    transition_status,
):
    from sentinelops.observability.tool_audit import SQLiteToolAudit
    from sentinelops.tools.registry import ToolGateway

    service, operator, snapshot, run, _ = setup
    states_before = tuple(
        item.model_copy(update={"restart_available": restart_available, "capacity_normal": False})
        if item.service == "cache"
        else item
        for item in snapshot.services
    )
    snapshot = snapshot.model_copy(update={"services": states_before})
    proposal = run.candidate_recovery
    restart = proposal.actions[0]
    if capacity_action:
        capacity = restart.model_copy(
            update={
                "action": restart.action.model_copy(
                    update={"kind": "restore_service_capacity"},
                )
            }
        )
        proposal = proposal.model_copy(update={"actions": (capacity, restart)})
    preview = ToolGateway(snapshot, SQLiteToolAudit(service.database)).invoke(
        "recovery_planning",
        "test",
        "recovery_simulation",
        {"actions": [item.action.model_dump(mode="json") for item in proposal.actions]},
    )
    plan = run.recovery_plan.model_copy(update={"proposal": proposal})
    run = run.model_copy(
        update={
            "candidate_recovery": proposal,
            "recovery_plan": plan,
            "recovery_preview": preview,
        }
    )
    approval = service.prepare(snapshot, run)
    result = approve(service, approval, operator)
    assert result.status == status and result.result.transition.status == transition_status
    assert result.result.verification.symptoms
    if status == "execution_failed":
        assert result.services == states_before and result.revision == 0
    else:
        assert result.services != states_before and result.revision == 1
    assert snapshot.services == states_before


def test_modified_approved_plan_fails_resumption(setup, monkeypatch):
    service, operator, snapshot, run, now = setup
    request = service.prepare(snapshot, run)

    def interrupt_execution(_binding):
        raise RuntimeError("test interruption")

    monkeypatch.setattr(service, "_execute_approved", interrupt_execution)
    with pytest.raises(RuntimeError):
        approve(service, request, operator)
    altered = request.model_copy(
        update={
            "plan": request.plan.model_copy(
                update={
                    "expected_effects": ("modified effect",),
                }
            )
        }
    )
    with closing(sqlite3.connect(service.database)) as db, db:
        db.execute("UPDATE recovery_sessions SET request=?", (altered.model_dump_json(),))
    restarted = RecoveryApproval(service.database, SECRET, clock=lambda: now[0])
    with pytest.raises(SafetyDenied, match="plan_modified"):
        restarted.continue_approved(request.binding, operator)
    assert states(service, request) == [
        state.model_dump(mode="json") for state in snapshot.services
    ]
