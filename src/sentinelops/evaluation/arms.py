"""Runtime-only policies for the five pre-specified experiments."""

import re
from datetime import timedelta

from sentinelops.agents import prompts
from sentinelops.agents.decisions import Candidate, ProposedAction, RecoveryDecision
from sentinelops.orchestration.workflow import InvestigationWorkflow, _Session
from sentinelops.tools.contracts import Contract
from sentinelops.tools.diagnostic_models import PreviewAction

ARMS = (
    "Rule-based",
    "Single-pass LLM",
    "Single-agent tool user",
    "Multi-agent without verification",
    "Full SentinelOps",
)

FIXED = prompts.COMMON + (
    " From the fixed evidence packet, give one root cause with exact citations and incident "
    "class and severity, or leave candidate null if evidence is inadequate. Propose a recovery "
    "only when justified by the diagnosis. Use the supplied action catalog and cite only "
    "evidence supporting the candidate."
)

# Ordered generic signal rules frozen using development telemetry.
RULES = (
    (r"expired|revoked", "Credential validity failure", "security", "restore_previous_config"),
    (
        r"unapproved|unexpected.*(?:session|identity)",
        "Unauthorized identity activity",
        "security",
        None,
    ),
    (
        r"permission expansion|unexpected.*entitlement",
        "Incorrect policy entitlement",
        "security",
        "correct_access_policy",
    ),
    (
        r"outbound.*(?:unexpected|unclassified)|unexpected outbound",
        "Unexpected external destination",
        "security",
        "isolate_service",
    ),
    (
        r"(?:revision|activation|release).*(?:denial|denied)|denied.*revision",
        "Release introduced a routing or authorization regression",
        "security",
        "rollback_release",
    ),
    (
        r"reload|configuration.*changed",
        "Configuration regression",
        "availability",
        "restore_previous_config",
    ),
    (
        r"stopped.*(?:reporting|returning|publishing)|heartbeat stopped|probe failed",
        "Service process failure",
        "availability",
        "restart_service",
    ),
    (
        r"pressure|saturation|backlog grew|queue depth grew",
        "Service capacity saturation",
        "performance",
        "restore_service_capacity",
    ),
)


class FixedDecision(Contract):
    candidate: Candidate | None = None
    recovery: RecoveryDecision


class BaselineWorkflow(InvestigationWorkflow):
    def __init__(self, provider, audit, arm):
        super().__init__(provider, audit)
        self.arm = arm

    def session(self, snapshot):
        return BaselineSession(self, snapshot)


class BaselineSession(_Session):
    def investigate(self, run):
        if self.workflow.arm not in ARMS[:2]:
            return super().investigate(run)
        run = run.model_copy(update={"investigation_rounds": 1})
        end = self.snapshot.alert_at
        args = {
            "service": self.snapshot.alert_service,
            "start": (end - timedelta(minutes=60)).isoformat(),
            "end": (end + timedelta(microseconds=1)).isoformat(),
            "limit": 8,
        }
        for name in ("log_search", "deployment_history"):
            run = self.tool(run, "investigation", name, args)
            if run.termination_reason:
                return run
        if self.workflow.arm == ARMS[0]:
            decision = rule_based(run)
        else:
            run, decision = self.ask(run, "investigation", FIXED, FixedDecision, retries=0)
            if decision is None:
                return run
        if decision.candidate is None:
            return self.stop(run, "fixed_packet_abstention")
        candidate = decision.candidate
        if not self.grounded(run, (*candidate.evidence_ids, *candidate.contrary_ids)):
            return self.stop(run, "invalid_hypothesis_evidence")
        run = run.model_copy(update={"verified": candidate, "candidates": (candidate,)})
        self.event(run, "fixed_packet_decision", candidate.model_dump(mode="json"))
        return self.finish_recovery(run, decision.recovery)

    def model_context(self, run, role):
        context = super().model_context(run, role)
        if self.workflow.arm in ARMS[:2] or (
            self.workflow.arm == ARMS[2] and run.stage == "recover"
        ):
            from sentinelops.simulation.runtime import RULES as catalog

            context["action_catalog"] = tuple(catalog)
        if self.workflow.arm == ARMS[2] and run.stage == "recover":
            context["supporting_ids"] = run.verified.evidence_ids
        return context

    def verify(self, run):
        # No verifier model call. The first-ranked investigator candidate is the handoff.
        self.next_node = "recover"
        self.event(run, "unverified_handoff", {"candidate_index": 0})
        return run.model_copy(update={"verified": run.candidates[0]})

    def recover(self, run):
        if self.workflow.arm != ARMS[2]:
            return super().recover(run)
        run, decision = self.ask(
            run,
            "investigation",
            prompts.COMMON + " Continue as the same investigator. Use the first candidate and "
            "its supporting_ids to propose justified actions from the catalog. Use no actions "
            "when recovery is unwarranted. Include prerequisites and possible side effects.",
            RecoveryDecision,
        )
        return run if decision is None else self.finish_recovery(run, decision)


def rule_based(run):
    for pattern, cause, category, action in RULES:
        for row in run.evidence:
            if not re.search(pattern, row.observation, re.IGNORECASE):
                continue
            candidate = Candidate(
                cause=cause,
                incident_class=category,
                severity="medium",
                evidence_ids=(row.evidence_id,),
            )
            steps = (
                ()
                if action is None
                else (
                    ProposedAction(
                        action=PreviewAction(kind=action, service=row.service),
                        evidence_ids=candidate.evidence_ids,
                        justification="Matched diagnostic rule.",
                        prerequisites="Verify scoped service state and required artifacts.",
                        possible_side_effects="Temporary simulated service disruption.",
                    ),
                )
            )
            return FixedDecision(
                candidate=candidate,
                recovery=RecoveryDecision(summary="Rule template", actions=steps),
            )
    return FixedDecision(recovery=RecoveryDecision(summary="No matching rule."))
