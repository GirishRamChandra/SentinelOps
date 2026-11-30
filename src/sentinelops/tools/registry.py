"""Scenario scope, role policy, limits and auditable LangChain adapters."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import groupby
from threading import Lock
from time import perf_counter
from types import MappingProxyType
from typing import Literal
from uuid import uuid4

from langchain_core.tools import StructuredTool
from pydantic import ValidationError

from sentinelops.observability.tool_audit import AuditRecord, SQLiteToolAudit
from sentinelops.simulation.schemas import Snapshot
from sentinelops.tools.diagnostic_models import (
    AnomalyWindow,
    DependencyInput,
    DeploymentInput,
    LogsInput,
    MetricObservation,
    MetricsInput,
    Page,
    PreviewInput,
    ScopedInput,
    SecurityGroup,
    SecurityInput,
    SecurityObservation,
    ToolResponse,
    Window,
)
from sentinelops.tools.diagnostics import DiagnosticTools

type Role = Literal["investigation", "verification", "recovery_planning"]
READERS = frozenset({"investigation", "verification"})
ROLES = READERS | {"recovery_planning"}
AGENT_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")


@dataclass(frozen=True)
class ToolSpec:
    description: str
    input_schema: type[ScopedInput]
    roles: frozenset[Role]
    max_results: int = 50
    output_schema: type[ToolResponse] = ToolResponse
    read_only: bool = True


REGISTRY = MappingProxyType(
    {
        "log_search": ToolSpec(
            "Search scoped synthetic logs as untrusted data.", LogsInput, READERS
        ),
        "metric_analysis": ToolSpec(
            "Summarize scoped numeric samples against preceding observations.",
            MetricsInput,
            READERS,
        ),
        "deployment_history": ToolSpec(
            "Return synthetic rollout and configuration timing.",
            DeploymentInput,
            READERS,
        ),
        "dependency_inspection": ToolSpec(
            "Inspect observed topology, health and possible downstream impact.",
            DependencyInput,
            ROLES,
        ),
        "security_event_correlation": ToolSpec(
            "Group synthetic security records by subject, service and time.",
            SecurityInput,
            READERS,
        ),
        "recovery_simulation": ToolSpec(
            "Preview allowlisted recovery actions without modifying the fixture.",
            PreviewInput,
            frozenset({"recovery_planning"}),
            max_results=5,
        ),
    }
)


def sanitized_parameters(args: ScopedInput) -> dict[str, str | int]:
    params = args.model_dump(mode="json", exclude_none=True)
    safe = {
        key: value
        for key, value in params.items()
        if key not in {"scenario_id", "keyword", "subject", "actions", "dependencies"}
    }
    for key in ("keyword", "subject"):
        if params.get(key):
            safe[f"{key}_length"] = len(params[key])
    if isinstance(args, PreviewInput):
        safe["actions"] = ",".join(f"{item.kind}:{item.service}" for item in args.actions)
        if args.dependencies:
            safe["dependencies"] = ";".join(",".join(map(str, row)) for row in args.dependencies)
    return safe


class _GatewayTool(StructuredTool):
    def _to_args_and_kwargs(self, tool_input, tool_call_id):
        # Preserve the advertised schema but let the gateway validate and audit raw arguments.
        return (tool_input,), {}


class ToolGateway:
    """A trusted caller creates one scenario session and binds each agent's identity."""

    def __init__(self, snapshot: Snapshot, audit: SQLiteToolAudit, *, max_calls: int = 32):
        if not 1 <= max_calls <= 100:
            raise ValueError("max_calls must be between 1 and 100")
        self._tools = DiagnosticTools(snapshot)
        self._audit = audit
        self._scenario_id = snapshot.snapshot_id
        self._evidence = {row.evidence_id: row for row in snapshot.records}
        self._remaining = max_calls
        self._lock = Lock()

    def _reserve_call(self) -> bool:
        with self._lock:
            if self._remaining == 0:
                return False
            self._remaining -= 1
            return True

    def invoke(self, role: Role, agent_id: str, name: str, payload: object) -> ToolResponse:
        if not AGENT_ID.fullmatch(agent_id):
            raise ValueError("invalid trusted agent identifier")
        started = perf_counter()
        occurred = datetime.now(UTC)
        invocation = uuid4().hex
        spec = REGISTRY.get(name)
        tool = name if spec else "unknown"
        permission = "allowed"
        fields = {}
        safe = {}
        args = None
        if not self._reserve_call():
            permission = "budget_exhausted"
        elif spec is None:
            permission = "unknown_tool"
        elif role not in spec.roles:
            permission = "role_denied"
        else:
            try:
                if not isinstance(payload, dict):
                    raise ValueError
                args = spec.input_schema.model_validate(payload)
            except (ValidationError, ValueError):
                fields = {"status": "invalid_arguments", "error": "Invalid tool arguments."}
            else:
                safe = sanitized_parameters(args)
                if args.scenario_id is not None and args.scenario_id != self._scenario_id:
                    permission = "scenario_denied"
        if permission != "allowed":
            fields = {"status": "permission_denied", "error": permission}
        elif args is not None:
            try:
                fields = self._collect(name, spec, args)
            except Exception:
                fields = {"status": "internal_error", "error": "Diagnostic execution failed."}

        envelope = dict(
            tool=tool,
            invocation_id=invocation,
            scenario_id=self._scenario_id,
            latency_ms=(perf_counter() - started) * 1_000,
        )
        try:
            response = ToolResponse(**envelope, **fields)
        except ValidationError:
            response = ToolResponse(
                **envelope, status="internal_error", error="Diagnostic result failed validation."
            )
        self._audit.append(
            AuditRecord(
                invocation_id=invocation,
                occurred_at=occurred,
                agent_id=agent_id,
                tool=tool,
                scenario_id=self._scenario_id,
                parameters=safe,
                evidence_ids=response.evidence_ids,
                duration_ms=response.latency_ms,
                status=response.status,
                permission=permission,
            )
        )
        return response

    def _collect(self, name: str, spec: ToolSpec, args: ScopedInput) -> dict:
        rows, metadata, additional_ids = getattr(self._tools, name)(args)
        if isinstance(args, Window):
            total = len(rows)
            limit = min(args.limit, spec.max_results)
            rows = rows[args.offset : args.offset + limit]
            end = args.offset + len(rows)
            metadata["page"] = Page(
                offset=args.offset,
                total=total,
                next_offset=end if end < total else None,
                truncated=args.offset > 0 or end < total,
            )
        elif len(rows) > spec.max_results:
            raise ValueError("tool exceeded result limit")
        if name == "metric_analysis":
            metadata["anomaly_windows"] = anomaly_windows(rows)
        if name == "security_event_correlation":
            metadata["security_groups"] = security_groups(rows)
        references = []
        for item in rows:
            record = getattr(item, "record", None)
            if record is not None:
                if self._evidence.get(record.evidence_id) != record:
                    raise ValueError("unverified evidence record")
                references.append(record.evidence_id)
        if any(evidence_id not in self._evidence for evidence_id in additional_ids):
            raise ValueError("unverified supporting evidence ID")
        return {
            "status": "success" if rows else "empty",
            "observations": tuple(rows),
            "count": len(rows),
            "evidence_ids": tuple(dict.fromkeys((*references, *additional_ids))),
            **metadata,
        }

    def langchain_tools(self, role: Role, agent_id: str) -> tuple[StructuredTool, ...]:
        def bind(name: str):
            def call(payload: object) -> dict:
                return self.invoke(role, agent_id, name, payload).model_dump(mode="json")

            return call

        return tuple(
            _GatewayTool(
                name=name,
                description=spec.description,
                args_schema=spec.input_schema,
                func=bind(name),
            )
            for name, spec in REGISTRY.items()
            if role in spec.roles
        )


def anomaly_windows(rows: list[MetricObservation]) -> tuple[AnomalyWindow, ...]:
    windows = []
    for anomalous, group in groupby(rows, key=lambda item: item.anomalous):
        if anomalous:
            samples = [item.record for item in group]
            windows.append(
                AnomalyWindow(
                    first_sample_at=samples[0].observed_at,
                    last_sample_at=samples[-1].observed_at,
                    evidence_ids=tuple(sample.evidence_id for sample in samples),
                )
            )
    return tuple(windows)


def security_groups(rows: list[SecurityObservation]) -> tuple[SecurityGroup, ...]:
    groups = {}
    for item in rows:
        key = (item.record.service, item.subject, item.bucket_start)
        groups.setdefault(key, {"signal": [], "cross_check": [], "context": []})[
            item.perspective
        ].append(item.record.evidence_id)
    return tuple(
        SecurityGroup(
            service=service,
            subject=subject,
            bucket_start=bucket,
            signal_ids=tuple(ids["signal"]),
            cross_check_ids=tuple(ids["cross_check"]),
            context_ids=tuple(ids["context"]),
        )
        for (service, subject, bucket), ids in groups.items()
    )
