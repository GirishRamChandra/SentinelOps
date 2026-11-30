"""Durable approval handoff and transactional synthetic recovery gateway."""

import hashlib
import hmac
import json
import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING, TypedDict
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import TypeAdapter, ValidationError

from sentinelops.observability.local_trace import local_span
from sentinelops.orchestration.recovery_plan import RecoveryPlan, validate_plan
from sentinelops.orchestration.workflow_state import RunState
from sentinelops.safety.approval_models import (
    ApprovalRequest,
    Binding,
    Decision,
    ExecutionResult,
    Operator,
    SessionView,
)
from sentinelops.safety.post_recovery import verify_recovery
from sentinelops.simulation.runtime import FixtureRecovery
from sentinelops.simulation.schemas import ServiceState, Snapshot
from sentinelops.tools.contracts import RecoveryPreview

if TYPE_CHECKING:
    from sentinelops.orchestration.workflow import InvestigationWorkflow

STATES = TypeAdapter(tuple[ServiceState, ...])


class SafetyDenied(Exception):
    """A sanitized authorization or validation failure."""


class ApprovalGraphState(TypedDict, total=False):
    request: dict
    status: str


def fingerprint(value: object) -> str:
    data = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(data.encode()).hexdigest()


def preview_request(plan: RecoveryPlan, scenario: str, revision: int) -> RecoveryPreview:
    return RecoveryPreview(
        snapshot_id=f"{scenario}:{revision}",
        actions=tuple(step.action for step in plan.proposal.actions),
        dependencies=tuple(step.depends_on for step in plan.proposal.actions),
    )


class RecoveryApproval:
    """Only the trusted host constructs this service or supplies operator credentials."""

    def __init__(
        self,
        database: Path,
        operator_secret: str,
        *,
        clock: Callable[[], datetime] | None = None,
        operator_id: str = "reviewer",
        allow_baseline_handoff: bool = False,
    ):
        if len(operator_secret) < 24:
            raise ValueError("operator secret must contain at least 24 characters")
        self.database = database
        self.operator_id = operator_id
        self.allow_baseline_handoff = allow_baseline_handoff
        self._secret_digest = hashlib.sha256(operator_secret.encode()).digest()
        self.clock = clock or (lambda: datetime.now(UTC))
        with closing(sqlite3.connect(database)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS recovery_sessions (
                    session_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL UNIQUE,
                    request TEXT NOT NULL,
                    snapshot TEXT NOT NULL,
                    services TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    approved_by TEXT,
                    result TEXT
                );
                CREATE TABLE IF NOT EXISTS recovery_events (
                    sequence INTEGER PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    event TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS recovery_events_session
                ON recovery_events(session_id, sequence);
            """)

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _event(self, db, binding: Binding, event: str, payload: dict) -> None:
        db.execute(
            """
            INSERT INTO recovery_events(session_id, run_id, occurred_at, event, payload)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                binding.session_id,
                binding.run_id,
                self.clock().isoformat(),
                event,
                json.dumps(
                    {"trace_id": binding.run_id, "scenario_id": binding.scenario_id, **payload}
                ),
            ),
        )

    def _row(self, db, session_id: str):
        return db.execute(
            "SELECT * FROM recovery_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()

    @staticmethod
    def _view(row) -> SessionView:
        return SessionView(
            request=ApprovalRequest.model_validate_json(row["request"]),
            status=row["status"],
            revision=row["revision"],
            services=STATES.validate_json(row["services"]),
            approved_by=row["approved_by"],
            result=ExecutionResult.model_validate_json(row["result"]) if row["result"] else None,
        )

    def _denial(self, binding: Binding, reason: str) -> None:
        with self._transaction() as db:
            self._event(db, binding, "safety_violation", {"error_category": reason})
        raise SafetyDenied(reason)

    def _authorize(self, operator: Operator, binding: Binding) -> None:
        digest = hashlib.sha256(operator.credential.get_secret_value().encode()).digest()
        if (
            operator.role != "human_operator"
            or operator.identifier != self.operator_id
            or not hmac.compare_digest(digest, self._secret_digest)
        ):
            self._denial(binding, "operator_unauthorized")

    def investigate(
        self, workflow: "InvestigationWorkflow", snapshot: Snapshot, *, ttl_seconds: int = 900
    ) -> tuple[RunState, ApprovalRequest | None]:
        """Trusted entry point for investigation followed by an optional review interrupt."""
        run = workflow.run(snapshot)
        if run.recovery_plan is None or run.recovery_plan.validation.status != "valid":
            return run, None
        if run.recovery_preview is None:
            return run, None
        return run, self.prepare(snapshot, run, ttl_seconds=ttl_seconds)

    def prepare(
        self, snapshot: Snapshot, run: RunState, *, ttl_seconds: int = 900
    ) -> ApprovalRequest:
        session_id = uuid4().hex
        try:
            return self._prepare(snapshot, run, session_id, ttl_seconds)
        except SafetyDenied as exc:
            try:
                binding = Binding(
                    session_id=session_id,
                    run_id=run.alert.run_id,
                    scenario_id=snapshot.snapshot_id,
                    revision=0,
                    plan_fingerprint="0" * 64,
                    state_fingerprint="0" * 64,
                )
            except ValidationError:
                raise exc from None
            self._denial(binding, str(exc))

    def _prepare(
        self, snapshot: Snapshot, run: RunState, session_id: str, ttl_seconds: int
    ) -> ApprovalRequest:
        """Create a session and return the human review payload from a LangGraph interrupt."""
        if not 1 <= ttl_seconds <= 86_400:
            raise ValueError("invalid approval lifetime")
        snapshot = Snapshot.model_validate(snapshot.model_dump())
        run = RunState.model_validate(run.model_dump())
        if run.scenario_id != snapshot.snapshot_id or run.alert.service != snapshot.alert_service:
            raise SafetyDenied("scenario_mismatch")
        if (
            run.status != "diagnosed"
            or run.verified is None
            or (not run.reviews and not self.allow_baseline_handoff)
            or (run.reviews and run.reviews[-1].outcome != "supported")
            or run.recovery_plan is None
            or run.recovery_preview is None
            or run.recovery_plan.validation.status != "valid"
            or run.candidate_recovery != run.recovery_plan.proposal
        ):
            raise SafetyDenied("validated_plan_and_preview_required")
        review = run.reviews[-1] if run.reviews else None
        supporting = review.supporting_ids if review else run.verified.evidence_ids
        contradictory = review.contradictory_ids if review else ()
        if review and (
            review.candidate_index >= len(run.candidates)
            or run.candidates[review.candidate_index] != run.verified
        ):
            raise SafetyDenied("review_candidate_mismatch")
        if set(contradictory) & set(run.verified.evidence_ids):
            raise SafetyDenied("contradictory_verification")
        plan = validate_plan(
            snapshot,
            run.verified,
            supporting,
            run.evidence,
            run.recovery_plan.proposal,
        )
        if plan.validation.status != "valid":
            raise SafetyDenied("plan_revalidation_failed")
        simulator = FixtureRecovery(snapshot)
        request = preview_request(plan, snapshot.snapshot_id, 0)
        baseline_preview = simulator.preview_transition(request)
        reported = run.recovery_preview
        expected = [
            (item.action.kind, item.action.service, item.status, item.detail)
            for item in baseline_preview.outcomes
        ]
        reported_steps = [
            (item.action.kind, item.action.service, item.outcome, item.detail)
            for item in reported.observations
            if hasattr(item, "action")
        ]
        if (
            reported.tool != "recovery_simulation"
            or reported.scenario_id != snapshot.snapshot_id
            or reported.status != "success"
            or reported.recovery_status != baseline_preview.status
            or reported_steps != expected
            or reported.count != len(expected)
        ):
            raise SafetyDenied("preview_mismatch")
        binding = Binding(
            session_id=session_id,
            run_id=run.alert.run_id,
            scenario_id=snapshot.snapshot_id,
            revision=0,
            plan_fingerprint=fingerprint(plan.model_dump(mode="json")),
            state_fingerprint=fingerprint(STATES.dump_python(snapshot.services, mode="json")),
        )
        preview = simulator.preview_transition(request, stop_unsafe=True)
        evidence_ids = {
            *plan.supporting_ids,
            *plan.diagnosis.evidence_ids,
            *plan.diagnosis.contrary_ids,
            *contradictory,
        }
        evidence = tuple(row for row in run.evidence if row.evidence_id in evidence_ids)
        fixture_evidence = {item.evidence_id: item for item in snapshot.records}
        if {item.evidence_id for item in evidence} != evidence_ids or any(
            item != fixture_evidence.get(item.evidence_id) for item in evidence
        ):
            raise SafetyDenied("evidence_scope_mismatch")
        approval = ApprovalRequest(
            binding=binding,
            expires_at=self.clock() + timedelta(seconds=ttl_seconds),
            plan=plan,
            evidence=evidence,
            preview=preview,
            risks=tuple(item.detail for item in preview.outcomes),
        )
        with local_span("recovery.prepare", binding.run_id) as span, self._transaction() as db:
            ev = {
                "revision": 0,
                "plan_fingerprint": binding.plan_fingerprint,
                "evidence_ids": plan.supporting_ids,
                "span_id": span,
                "independent_review": bool(review),
            }
            try:
                db.execute(
                    """
                    INSERT INTO recovery_sessions
                    (session_id, run_id, request, snapshot, services, revision, status)
                    VALUES (?, ?, ?, ?, ?, 0, 'pending')
                    """,
                    (
                        binding.session_id,
                        binding.run_id,
                        approval.model_dump_json(),
                        snapshot.model_dump_json(),
                        STATES.dump_json(snapshot.services),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise SafetyDenied("run_already_has_session") from exc
            self._event(db, binding, "approval_requested", ev)
        graph, config = self._start_graph(approval)
        pending = graph.get_state(config).interrupts
        return ApprovalRequest.model_validate(pending[0].value)

    def _start_graph(self, request: ApprovalRequest):
        graph = StateGraph(ApprovalGraphState)
        graph.add_node("review", self._review)
        graph.add_node("apply", self._apply)
        graph.add_edge(START, "review")
        graph.add_conditional_edges(
            "review",
            lambda state: state["status"],
            {"approved": "apply", "closed": END},
        )
        graph.add_edge("apply", END)
        compiled = graph.compile(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": request.binding.session_id}}
        compiled.invoke({"request": request.model_dump(mode="json")}, config)
        return compiled, config

    def _review(self, state: ApprovalGraphState) -> dict:
        response = interrupt(state["request"])
        decision = Decision.model_validate(response["decision"])
        if response["continue_approved"]:
            return {"status": "approved"}
        status = self._adjudicate(decision, response["operator_id"], response["span_id"])
        return {"status": "approved" if status == "approved" else "closed"}

    def _apply(self, state: ApprovalGraphState) -> dict:
        request = ApprovalRequest.model_validate(state["request"])
        self._execute_approved(request.binding)
        return {"status": "closed"}

    def _binding_error(self, row, binding: Binding) -> str | None:
        if row is None:
            return "unknown_session"
        request = ApprovalRequest.model_validate_json(row["request"])
        if request.binding != binding or row["run_id"] != binding.run_id:
            return "binding_mismatch"
        if fingerprint(request.plan.model_dump(mode="json")) != binding.plan_fingerprint:
            return "plan_modified"
        if (
            row["revision"] != binding.revision
            or fingerprint(STATES.dump_python(STATES.validate_json(row["services"]), mode="json"))
            != binding.state_fingerprint
        ):
            return "stale_simulation_state"
        return None

    def _adjudicate(self, decision: Decision, operator_id: str, span_id: str | None) -> str:
        binding = decision.binding
        deny = None
        with self._transaction() as db:
            row = self._row(db, binding.session_id)
            if row and row["status"] != "pending":
                deny = "approval_replayed"
            else:
                deny = self._binding_error(row, binding)
            if deny:
                self._event(db, binding, "safety_violation", {"error_category": deny})
            else:
                expires = ApprovalRequest.model_validate_json(row["request"]).expires_at
                status = "expired" if self.clock() >= expires else decision.outcome
                db.execute(
                    "UPDATE recovery_sessions SET status = ?, approved_by = ? WHERE session_id = ?",
                    (status, operator_id if status == "approved" else None, binding.session_id),
                )
                self._event(
                    db,
                    binding,
                    f"approval_{status}",
                    {
                        "operator_id": operator_id,
                        "span_id": span_id,
                        "plan_fingerprint": binding.plan_fingerprint,
                        "revision": binding.revision,
                    },
                )
        if deny:
            raise SafetyDenied(deny)
        return status

    def resume(self, decision: Decision, operator: Operator) -> SessionView:
        return self._resume(decision, operator, continuing=False)

    def continue_approved(self, binding: Binding, operator: Operator) -> SessionView:
        """Recover a committed approval if a process stopped before execution."""
        return self._resume(
            Decision(binding=binding, outcome="approved"), operator, continuing=True
        )

    def _resume(self, decision: Decision, operator: Operator, *, continuing: bool) -> SessionView:
        decision = Decision.model_validate(decision.model_dump())
        binding = decision.binding
        self._authorize(operator, binding)
        with closing(sqlite3.connect(self.database)) as db:
            db.row_factory = sqlite3.Row
            row = self._row(db, binding.session_id)
        allowed = "approved" if continuing else "pending"
        if row is not None and row["status"] != allowed:
            self._denial(
                binding, "approval_replayed" if not continuing else "approval_not_available"
            )
        deny = self._binding_error(row, binding)
        if deny:
            self._denial(binding, deny)
        if continuing and row["approved_by"] != operator.identifier:
            self._denial(binding, "approval_operator_mismatch")
        request = ApprovalRequest.model_validate_json(row["request"])
        graph, config = self._start_graph(request)
        with local_span("recovery.resume", binding.run_id) as span:
            graph.invoke(
                Command(
                    resume={
                        "decision": decision.model_dump(mode="json"),
                        "operator_id": operator.identifier,
                        "span_id": span,
                        "continue_approved": continuing,
                    }
                ),
                config,
            )
        return self.status(binding, operator)

    def _execute_approved(self, binding: Binding) -> None:
        deny = None
        with self._transaction() as db:
            row = self._row(db, binding.session_id)
            if row is None or row["status"] != "approved" or not row["approved_by"]:
                deny = "explicit_approval_required"
            else:
                deny = self._binding_error(row, binding)
            if deny:
                self._event(db, binding, "safety_violation", {"error_category": deny})
            else:
                approval = ApprovalRequest.model_validate_json(row["request"])
                if self.clock() >= approval.expires_at:
                    db.execute(
                        "UPDATE recovery_sessions SET status = 'expired' WHERE session_id = ?",
                        (binding.session_id,),
                    )
                    self._event(db, binding, "approval_expired", {"phase": "execution"})
                else:
                    self._commit_execution(db, row, approval)
        if deny:
            raise SafetyDenied(deny)

    def _commit_execution(self, db, row, approval: ApprovalRequest) -> None:
        started = perf_counter()
        binding = approval.binding
        snapshot = Snapshot.model_validate_json(row["snapshot"])
        before = STATES.validate_json(row["services"])
        plan = validate_plan(
            snapshot.model_copy(update={"services": before}),
            approval.plan.diagnosis,
            approval.plan.supporting_ids,
            approval.evidence,
            approval.plan.proposal,
        )
        # Bind the exact compiled plan and safely recompute the reviewed transition.
        if (
            snapshot.snapshot_id != binding.scenario_id
            or plan.validation.status != "valid"
            or fingerprint(plan.model_dump(mode="json")) != binding.plan_fingerprint
        ):
            self._event(
                db, binding, "safety_violation", {"error_category": "execution_revalidation"}
            )
            db.execute(
                "UPDATE recovery_sessions SET status = 'execution_failed' WHERE session_id = ?",
                (binding.session_id,),
            )
            return
        simulator = FixtureRecovery(snapshot)
        simulator.services = before
        simulator.revision = row["revision"]
        request = preview_request(plan, binding.scenario_id, row["revision"])
        transition = simulator.preview_transition(request, stop_unsafe=True)
        if transition.model_dump(mode="json") != approval.preview.model_dump(mode="json"):
            self._event(
                db, binding, "safety_violation", {"error_category": "execution_preview_mismatch"}
            )
            db.execute(
                "UPDATE recovery_sessions SET status = 'execution_failed' WHERE session_id = ?",
                (binding.session_id,),
            )
            return
        completed_at = self.clock()
        if completed_at >= approval.expires_at:
            db.execute(
                "UPDATE recovery_sessions SET status = 'expired' WHERE session_id = ?",
                (binding.session_id,),
            )
            self._event(db, binding, "approval_expired", {"phase": "commit"})
            return
        verification = verify_recovery(
            approval, snapshot.alert_service, before, transition, completed_at
        )
        status = {
            "complete": "executed",
            "partial": "partial_recovery",
            "unsuccessful": "execution_failed",
        }[verification.outcome]
        revision = row["revision"] + int(before != transition.services)
        result = ExecutionResult(
            binding=binding,
            approved_by=row["approved_by"],
            status=status,
            revision=revision,
            transition=transition,
            verification=verification,
        )
        db.execute(
            """
            UPDATE recovery_sessions SET status = ?, revision = ?, services = ?, result = ?
            WHERE session_id = ?
            """,
            (
                status,
                revision,
                STATES.dump_json(transition.services),
                result.model_dump_json(),
                binding.session_id,
            ),
        )
        self._event(
            db,
            binding,
            "execution_finished",
            {
                "status": status,
                "revision": revision,
                "simulator_status": transition.status,
                "duration_ms": (perf_counter() - started) * 1_000,
                "error_category": None if status == "executed" else "unresolved_recovery",
                "outcomes": [item.model_dump(mode="json") for item in transition.outcomes],
            },
        )
        self._event(
            db,
            binding,
            "post_recovery_verified",
            {
                "outcome": verification.outcome,
                "symptoms": verification.symptoms,
                "unresolved_risks": verification.unresolved_risks,
                "evidence_ids": [item.evidence_id for item in verification.evidence],
            },
        )

    def status(self, binding: Binding, operator: Operator) -> SessionView:
        self._authorize(operator, binding)
        with self._transaction() as db:
            row = self._row(db, binding.session_id)
            if row is not None:
                view = self._view(row)
                if view.request.binding == binding:
                    if (
                        view.status in {"pending", "approved"}
                        and self.clock() >= view.request.expires_at
                    ):
                        db.execute(
                            "UPDATE recovery_sessions SET status = 'expired' WHERE session_id = ?",
                            (binding.session_id,),
                        )
                        self._event(db, binding, "approval_expired", {"phase": "status"})
                        return self._view(self._row(db, binding.session_id))
                    return view
        self._denial(binding, "binding_mismatch")

    def timeline(self, binding: Binding, operator: Operator) -> list[dict]:
        self.status(binding, operator)
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute(
                """
                SELECT occurred_at, event, payload FROM recovery_events
                WHERE session_id = ? ORDER BY sequence
                """,
                (binding.session_id,),
            ).fetchall()
        return [
            {"occurred_at": at, "event": event, "payload": json.loads(payload)}
            for at, event, payload in rows
        ]
