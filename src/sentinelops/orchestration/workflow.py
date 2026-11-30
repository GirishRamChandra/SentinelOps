"""Bounded LangGraph orchestration for defensive synthetic investigations."""

import json
import re
import sqlite3
from collections import Counter
from datetime import timedelta
from time import monotonic, perf_counter
from typing import Literal
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ValidationError

from sentinelops.agents import prompts
from sentinelops.agents.decisions import (
    IndependentReview,
    InitialToolDecision,
    InvestigationDecision,
    NoEvidenceDecision,
    RecoveryDecision,
    ToolSelection,
    corroboration_schema,
)
from sentinelops.agents.provider import ModelError, ModelProvider, ModelTimeout
from sentinelops.observability.investigation_audit import InvestigationAudit
from sentinelops.observability.tool_audit import SQLiteToolAudit
from sentinelops.orchestration.recovery_plan import validate_plan
from sentinelops.orchestration.state import Alert
from sentinelops.orchestration.workflow_state import GraphState, Limits, ModelCall, RunState
from sentinelops.simulation.runtime import RULES
from sentinelops.simulation.schemas import Snapshot
from sentinelops.tools.registry import REGISTRY, Role, ToolGateway, sanitized_parameters

DATA_GAP = re.compile(
    r"\b(?:audit|telemetry|logs?|records?|traces?|metrics?|samples?)\b"
    r"[^.!?]{0,64}\b(?:missing|unavailable|absent|not collected)\b",
    re.IGNORECASE,
)


type Node = Literal[
    "initialize", "investigate", "diagnostic", "verify", "recover", "preview", "finalize"
]


class InvestigationWorkflow:
    def __init__(
        self, provider: ModelProvider, audit: SQLiteToolAudit, limits: Limits | None = None
    ):
        self.provider = provider
        self.audit = audit
        self.timeline = InvestigationAudit(audit.database)
        self.limits = limits or Limits()

    def session(self, snapshot: Snapshot):
        return _Session(self, snapshot)

    def run(self, snapshot: Snapshot, incident_description: str | None = None) -> RunState:
        session = self.session(snapshot)
        initial = RunState(
            scenario_id=snapshot.snapshot_id,
            alert=Alert(
                run_id=uuid4().hex,
                service=snapshot.alert_service,
                summary=snapshot.alert_summary
                if incident_description is None
                else incident_description,
            ),
        )
        graph = session.graph()
        session.deadline = monotonic() + self.limits.time_seconds
        return graph.invoke(
            {"run": initial},
            {"recursion_limit": 2 * (self.limits.model_calls + self.limits.tool_calls) + 10},
        )["run"]


class _Session:
    """All mutable orchestration resources are scoped to this graph invocation."""

    def __init__(self, workflow: InvestigationWorkflow, snapshot: Snapshot):
        self.workflow = workflow
        self.provider = workflow.provider
        self.limits = workflow.limits
        self.snapshot = snapshot
        self.gateway = ToolGateway(snapshot, workflow.audit, max_calls=self.limits.tool_calls)
        self.records = {row.evidence_id: row for row in snapshot.records}
        self.requests = Counter()
        self.tool_parameters = []
        self.next_node: Node = "initialize"
        self.pending: tuple[Role, ToolSelection] | None = None
        self.deadline = 0.0

    def graph(self):
        graph = StateGraph(GraphState)
        for name in ("initialize", "investigate", "diagnostic", "verify", "recover", "preview"):
            graph.add_node(name, self.wrap(name))
            graph.add_conditional_edges(
                name,
                self.route,
                {
                    "investigate": "investigate",
                    "diagnostic": "diagnostic",
                    "verify": "verify",
                    "recover": "recover",
                    "preview": "preview",
                    "finalize": "finalize",
                },
            )
        graph.add_node("finalize", self.wrap("finalize"))
        graph.add_edge(START, "initialize")
        graph.add_edge("finalize", END)
        return graph.compile()

    def route(self, _state: GraphState) -> Node:
        return self.next_node

    def wrap(self, stage: Node):
        def execute(state: GraphState) -> GraphState:
            run = state["run"].model_copy(update={"stage": stage})
            self.event(run, "transition", {"stage": stage})
            return {"run": getattr(self, stage)(run)}

        return execute

    def event(self, run: RunState, event: str, payload: dict) -> None:
        self.workflow.timeline.record(run.alert.run_id, run.stage, event, payload)

    def stop(self, run: RunState, reason: str, *, failed: bool = False) -> RunState:
        self.next_node = "finalize"
        status = "failed" if failed else "diagnosed" if run.verified else "abstained"
        return run.model_copy(update={"status": status, "termination_reason": reason})

    def initialize(self, run: RunState) -> RunState:
        self.event(run, "incident", {"scenario_id": run.scenario_id, "service": run.alert.service})
        self.next_node = "investigate"
        return run

    def finalize(self, run: RunState) -> RunState:
        self.event(
            run,
            "termination",
            {
                "status": run.status,
                "reason": run.termination_reason,
                "tool_attempts": run.tool_attempts,
                "model_calls": len(run.model_calls),
            },
        )
        return run

    def model_context(self, run: RunState, role: Role) -> dict:
        priority = {
            evidence_id
            for candidate in run.candidates
            for evidence_id in (*candidate.evidence_ids, *candidate.contrary_ids)
        }
        if run.reviews:
            priority.update(run.reviews[-1].supporting_ids)
            priority.update(run.reviews[-1].contradictory_ids)
        ledger = [row for row in run.evidence if row.evidence_id in priority]
        recent = [row for row in run.evidence if row.evidence_id not in priority]
        recent.sort(
            key=lambda row: (
                row.attributes.code in {"observation", "review", "cross_check"},
                row.observed_at,
                row.evidence_id,
            )
        )
        ledger.extend(recent[-16:])
        ledger.sort(key=lambda row: (row.observed_at, row.evidence_id))
        context = {
            "incident": {"service": run.alert.service, "description": run.alert.summary},
            "services": [state.service for state in self.snapshot.services],
            "remaining_tool_calls": self.limits.tool_calls - run.tool_attempts,
            "evidence": [
                {
                    "evidence_id": row.evidence_id,
                    "service": row.service,
                    "timestamp": row.observed_at.isoformat(),
                    "kind": row.evidence_type,
                    "observation": row.observation[:360],
                    "attributes": row.attributes.model_dump(mode="json", exclude_none=True),
                }
                for row in ledger
            ],
        }
        if role == "recovery_planning":
            context["verified"] = run.verified.model_dump(mode="json")
            context["verification"] = (
                run.reviews[-1].model_dump(mode="json", exclude_none=True)
                if run.reviews
                else {"supporting_ids": run.verified.evidence_ids}
            )
            context["action_catalog"] = {
                kind: {"side_effect": rule.side_effect} for kind, rule in RULES.items()
            }
        else:
            context["tools"] = [name for name, spec in REGISTRY.items() if role in spec.roles]
            context["tool_descriptions"] = {
                name: REGISTRY[name].description for name in context["tools"]
            }
            context["required_tool_fields"] = {"metric_analysis": ["metric"]}
            if role == "investigation":
                context["recent_tool_results"] = [
                    {
                        "tool": item.tool,
                        "arguments": arguments,
                        "status": item.status,
                        "count": item.count,
                        "warnings": item.warnings,
                        "anomaly_windows": [
                            window.model_dump(mode="json") for window in item.anomaly_windows
                        ],
                    }
                    for item, arguments in zip(
                        run.tool_history[-4:], self.tool_parameters[-4:], strict=True
                    )
                ]
                context["previous_review"] = (
                    run.reviews[-1].model_dump(mode="json", exclude_none=True)
                    if run.reviews
                    else None
                )
            context["candidates"] = [item.model_dump(mode="json") for item in run.candidates]
        return context

    def ask[T: BaseModel](
        self,
        run: RunState,
        role: Role,
        system: str,
        schema: type[T],
        *,
        retries: int | None = None,
    ) -> tuple[RunState, T | None]:
        context = self.model_context(run, role)
        if system == prompts.CORROBORATION:
            context["tools"] = [
                name for name in context["tools"] if name != run.tool_history[-1].tool
            ]
        feedback = None
        for attempt in range((self.limits.retries if retries is None else retries) + 1):
            remaining = self.deadline - monotonic()
            if remaining <= 0:
                return self.stop(run, "time_limit"), None
            if len(run.model_calls) >= self.limits.model_calls:
                return self.stop(run, "model_call_limit"), None
            timeout = min(remaining, self.limits.model_timeout)
            started = perf_counter()
            reply = None
            decision = None
            error = None
            status = "valid"
            try:
                reply = self.provider.generate(
                    system,
                    json.dumps({**context, "retry": attempt > 0, "correction": feedback}),
                    schema,
                    timeout,
                )
                decision = schema.model_validate_json(reply.content)
                request = getattr(decision, "tool", None) or getattr(decision, "follow_up", None)
                if request is not None:
                    REGISTRY[request.name].input_schema.model_validate(self.arguments(request))
            except ValidationError as exc:
                locations = [
                    ".".join(str(part) for part in issue["loc"])
                    for issue in exc.errors(include_input=False, include_context=False)[:5]
                ]
                feedback = "Correct these schema fields: " + ", ".join(locations)
                decision = None
                status, error = "invalid_output", feedback
            except ModelTimeout as exc:
                status, error = "timeout", str(exc)
            except ModelError as exc:
                status, error = "provider_error", str(exc)
            metadata = ModelCall(
                invocation_id=uuid4().hex,
                stage=run.stage,
                model=self.provider.name,
                duration_ms=(perf_counter() - started) * 1_000,
                status=status,
                prompt_tokens=reply.prompt_tokens if reply else None,
                output_tokens=reply.output_tokens if reply else None,
                error=error,
            )
            self.event(run, "model_call", metadata.model_dump(mode="json"))
            run = run.model_copy(update={"model_calls": (*run.model_calls, metadata)})
            if monotonic() >= self.deadline:
                return self.stop(run, "time_limit"), None
            if decision is not None:
                return run, decision
        return self.stop(run, f"model_{status}", failed=not bool(run.verified)), None

    def grounded(self, run: RunState, ids) -> bool:
        missing = set(ids) - {row.evidence_id for row in run.evidence}
        if missing:
            self.event(run, "evidence_rejected", {"uncollected_count": len(missing)})
        return not missing

    def investigate(self, run: RunState) -> RunState:
        if run.investigation_rounds >= self.limits.investigation_rounds:
            return self.stop(run, "investigation_iteration_limit")
        run = run.model_copy(update={"investigation_rounds": run.investigation_rounds + 1})
        if run.investigation_rounds == 1:
            system, schema = prompts.INITIAL_INVESTIGATION, InitialToolDecision
        elif run.evidence and run.tool_attempts < self.limits.min_diagnostic_reads:
            system = prompts.CORROBORATION
            schema = corroboration_schema(run.tool_history[-1].tool)
        elif run.evidence:
            system, schema = prompts.INVESTIGATION, InvestigationDecision
        else:
            system, schema = prompts.EMPTY_INVESTIGATION, NoEvidenceDecision
        run, decision = self.ask(run, "investigation", system, schema)
        if decision is None:
            return run
        for candidate in decision.candidates:
            if not self.grounded(run, (*candidate.evidence_ids, *candidate.contrary_ids)):
                return self.stop(run, "invalid_hypothesis_evidence")
        self.event(
            run,
            "investigation_decision",
            {
                "choice": decision.choice,
                "summary": decision.summary,
                "candidates": [item.model_dump(mode="json") for item in decision.candidates],
            },
        )
        if decision.choice == "abstain":
            return self.stop(run, "investigator_insufficient_evidence")
        if decision.tool is not None:
            self.pending = ("investigation", decision.tool)
            self.next_node = "diagnostic"
            return run
        self.next_node = "verify"
        return run.model_copy(update={"candidates": decision.candidates})

    def verify(self, run: RunState) -> RunState:
        if run.verification_cycles >= self.limits.verification_cycles:
            return self.stop(run, "verification_cycle_limit")
        run = run.model_copy(update={"verification_cycles": run.verification_cycles + 1})
        run, decision = self.ask(run, "verification", prompts.VERIFICATION, IndependentReview)
        if decision is None:
            return run
        if not self.grounded(run, (*decision.supporting_ids, *decision.contradictory_ids)):
            return self.stop(run, "invalid_verification_evidence")
        selected = None
        if decision.candidate_index is not None:
            if decision.candidate_index >= len(run.candidates):
                return self.stop(run, "invalid_candidate_reference")
            selected = run.candidates[decision.candidate_index]
        self.event(
            run,
            "verification_decision",
            decision.model_dump(
                mode="json",
                exclude={"follow_up"},
            ),
        )
        run = run.model_copy(update={"reviews": (*run.reviews, decision)})
        if decision.follow_up is not None:
            self.pending = ("verification", decision.follow_up)
            self.next_node = "diagnostic"
        elif decision.outcome == "contradicted":
            self.next_node = "investigate"
        elif decision.outcome == "supported":
            overlap = set(selected.evidence_ids) & set(decision.supporting_ids)
            if not overlap:
                return self.stop(run, "verification_missing_candidate_support")
            context_codes = {"alert", "probe", "topology", "inventory", "cross_check"}
            if all(self.records[key].attributes.code in context_codes for key in overlap):
                self.event(
                    run,
                    "verification_rejected",
                    {
                        "reason": "Candidate and reviewer share only context or generic alerts.",
                        "evidence_ids": sorted(overlap),
                    },
                )
                return self.stop(run, "verification_context_only_support")
            gap_ids = sorted(
                key for key in overlap if DATA_GAP.search(self.records[key].observation)
            )
            if gap_ids:
                self.event(
                    run,
                    "verification_rejected",
                    {
                        "reason": "A telemetry gap was offered as positive causal support.",
                        "evidence_ids": gap_ids,
                    },
                )
                return self.stop(run, "verification_data_gap_as_support")
            if set(decision.supporting_ids) & set(selected.contrary_ids) or set(
                decision.contradictory_ids
            ) & set(selected.evidence_ids):
                return self.stop(run, "verification_conflicting_support")
            self.next_node = "recover"
            run = run.model_copy(update={"verified": selected})
        else:
            return self.stop(run, "verifier_insufficient_evidence")
        return run

    def arguments(self, request: ToolSelection) -> dict:
        last = self.snapshot.alert_at
        payload = request.model_dump(
            mode="json", exclude_none=True, exclude={"name", "lookback_minutes"}
        )
        payload.update(
            start=(last - timedelta(minutes=request.lookback_minutes)).isoformat(),
            end=(last + timedelta(microseconds=1)).isoformat(),
        )
        return payload

    def diagnostic(self, run: RunState) -> RunState:
        role, request = self.pending
        self.pending = None
        self.next_node = "investigate"
        return self.tool(run, role, request.name, self.arguments(request))

    def recover(self, run: RunState) -> RunState:
        run, decision = self.ask(run, "recovery_planning", prompts.RECOVERY, RecoveryDecision)
        if decision is None:
            return run
        return self.finish_recovery(run, decision)

    def finish_recovery(self, run: RunState, decision: RecoveryDecision) -> RunState:
        supporting = run.reviews[-1].supporting_ids if run.reviews else run.verified.evidence_ids
        support = set(supporting)
        for item in decision.actions:
            if not self.grounded(run, item.evidence_ids) or not set(item.evidence_ids) <= support:
                self.event(
                    run,
                    "recovery_validation",
                    {
                        "status": "insufficient_support",
                        "issues": ["Action cites unverified evidence."],
                    },
                )
                return self.stop(run, "recovery_plan_unverified_evidence")
        self.event(run, "recovery_decision", decision.model_dump(mode="json"))
        run = run.model_copy(update={"candidate_recovery": decision})
        if not decision.actions:
            return self.stop(run, "diagnosed_no_justified_recovery")
        plan = validate_plan(
            self.snapshot,
            run.verified,
            supporting,
            run.evidence,
            decision,
        )
        self.event(run, "recovery_validation", plan.validation.model_dump(mode="json"))
        run = run.model_copy(update={"recovery_plan": plan})
        if plan.validation.status != "valid":
            return self.stop(run, f"recovery_plan_{plan.validation.status}")
        self.next_node = "preview"
        return run

    def preview(self, run: RunState) -> RunState:
        payload = {
            "actions": [
                item.action.model_dump(mode="json") for item in run.candidate_recovery.actions
            ]
        }
        dependencies = [item.depends_on for item in run.candidate_recovery.actions]
        if any(dependencies):
            payload["dependencies"] = dependencies
        run = self.tool(run, "recovery_planning", "recovery_simulation", payload)
        if run.termination_reason:
            return run
        unresolved = tuple(
            item.detail
            for item in run.recovery_preview.observations
            if item.outcome in {"failed", "rejected"}
        )
        state = {item.service: item for item in run.recovery_plan.current_state}
        for item in run.recovery_preview.observations:
            if item.outcome == "applied":
                service = item.action.service
                state[service] = state[service].model_copy(
                    update={item.expected_field: item.expected_value}
                )
        plan = run.recovery_plan.model_copy(
            update={
                "unresolved_issues": unresolved,
                "predicted_state": tuple(state.values()),
            }
        )
        run = run.model_copy(update={"recovery_plan": plan})
        return self.stop(run, f"recovery_preview_{run.recovery_preview.recovery_status}")

    def tool(self, run: RunState, role: Role, name: str, payload: dict) -> RunState:
        if monotonic() >= self.deadline:
            return self.stop(run, "time_limit")
        if run.tool_attempts >= self.limits.tool_calls:
            return self.stop(run, "tool_call_limit")
        spec = REGISTRY.get(name)
        safe_arguments = {}
        try:
            validated = spec.input_schema.model_validate(payload) if spec else None
            canonical = (
                validated.model_dump(mode="json", exclude_none=True) if validated else payload
            )
            if validated:
                safe_arguments = sanitized_parameters(validated)
        except ValidationError:
            canonical = payload
        signature = (name, json.dumps(canonical, sort_keys=True))
        if self.requests[signature] >= self.limits.identical_requests:
            return self.stop(run, "identical_tool_request_limit")
        self.requests[signature] += 1
        run = run.model_copy(update={"tool_attempts": run.tool_attempts + 1})
        try:
            result = self.gateway.invoke(role, f"{run.alert.run_id}-{role}", name, payload)
        except sqlite3.Error:
            return self.stop(run, "tool_audit_unavailable", failed=True)
        self.tool_parameters.append(safe_arguments)
        self.event(
            run,
            "tool_call",
            {
                "role": role,
                "tool": result.tool,
                "arguments": safe_arguments,
                "invocation_id": result.invocation_id,
                "status": result.status,
                "duration_ms": result.latency_ms,
                "evidence_ids": result.evidence_ids,
                "recovery_status": result.recovery_status,
                "preview_outcomes": [item.model_dump(mode="json") for item in result.observations]
                if name == "recovery_simulation"
                else [],
            },
        )
        run = run.model_copy(
            update={
                "tool_history": (*run.tool_history, result),
                "warnings": tuple(dict.fromkeys((*run.warnings, *result.warnings))),
            }
        )
        if (
            result.scenario_id != run.scenario_id
            or not set(result.evidence_ids) <= self.records.keys()
        ):
            return self.stop(run, "tool_evidence_scope_failure", failed=True)
        collected = dict.fromkeys(
            (*[row.evidence_id for row in run.evidence], *result.evidence_ids)
        )
        run = run.model_copy(update={"evidence": tuple(self.records[key] for key in collected)})
        if monotonic() >= self.deadline:
            return self.stop(run, "time_limit")
        if name == "recovery_simulation":
            if result.recovery_status is None:
                return self.stop(run, "recovery_preview_unavailable")
            run = run.model_copy(update={"recovery_preview": result})
        return run
