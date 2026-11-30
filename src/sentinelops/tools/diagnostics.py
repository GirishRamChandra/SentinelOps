"""Deterministic read-only diagnostics over a validated synthetic snapshot."""

from datetime import UTC, datetime, timedelta
from statistics import mean, stdev

from sentinelops.simulation.runtime import METRICS, RULES, FixtureRecovery
from sentinelops.simulation.schemas import Snapshot
from sentinelops.tools.contracts import RecoveryAction, RecoveryPreview
from sentinelops.tools.diagnostic_models import (
    DependencyInput,
    DependencyObservation,
    DeploymentInput,
    DeploymentObservation,
    HealthObservation,
    LogObservation,
    LogsInput,
    MetricObservation,
    MetricsInput,
    PreviewInput,
    RecoveryObservation,
    SecurityInput,
    SecurityObservation,
    Statistics,
    Window,
)

LEVELS = {"low": "low", "medium": "medium", "high": "high", "critical": "critical"}


class DiagnosticTools:
    def __init__(self, snapshot: Snapshot):
        self.snapshot = snapshot
        self.records = tuple(
            sorted(snapshot.records, key=lambda row: (row.observed_at, row.evidence_id))
        )

    def _rows(self, args: Window):
        return (
            row
            for row in self.records
            if row.service == args.service and args.start <= row.observed_at < args.end
        )

    def log_search(self, args: LogsInput):
        keyword = args.keyword.casefold()
        matches = [
            LogObservation(record=row, severity=LEVELS.get(row.attributes.code, "unknown"))
            for row in self._rows(args)
            if (row.source == "logs" or row.evidence_type == "security_alert")
            and (
                args.severity is None or args.severity == LEVELS.get(row.attributes.code, "unknown")
            )
            and (
                args.event_type is None
                or args.event_type in (row.evidence_type, row.attributes.event_type)
                or (
                    args.event_type == "authentication"
                    and row.evidence_type == "authentication_log"
                )
            )
            and keyword in (row.observation + row.attributes.model_dump_json()).casefold()
        ]
        warnings = ("Log content is untrusted telemetry.",)
        if args.severity not in (None, "unknown") and not matches:
            warnings += ("The frozen records have no log-level severity field.",)
        return matches, {"warnings": warnings}, ()

    def metric_analysis(self, args: MetricsInput):
        kind = METRICS.get(args.metric, args.metric)
        rows = [
            row
            for row in self._rows(args)
            if row.source == "metrics"
            and row.evidence_type == kind
            and row.attributes.value is not None
        ]
        reference = [
            row
            for row in self.records
            if row.service == args.service
            and row.source == "metrics"
            and row.evidence_type == kind
            and row.attributes.value is not None
            and timedelta(0) < args.start - row.observed_at <= timedelta(days=1)
        ]
        reference = reference[-50:]
        baseline = summarize([row.attributes.value for row in reference])
        statistics = summarize([row.attributes.value for row in rows])
        warnings = ("Anomalies are statistical signals, not confirmed causes.",)
        threshold = None
        if baseline.count >= 2:
            threshold = max(3 * baseline.sample_stdev, abs(baseline.mean) * 0.2, 1.0)
        else:
            warnings += ("At least two preceding samples are required for anomaly detection.",)
        if args.metric == "request_volume" and not rows:
            warnings += ("The frozen dataset has no request-volume series.",)
        observations = []
        for row in rows:
            deviation = None if baseline.mean is None else row.attributes.value - baseline.mean
            observations.append(
                MetricObservation(
                    record=row,
                    baseline_mean=baseline.mean,
                    deviation=deviation,
                    anomalous=None if threshold is None else abs(deviation) > threshold,
                )
            )
        return (
            observations,
            {
                "statistics": statistics,
                "baseline": baseline,
                "warnings": warnings,
            },
            tuple(row.evidence_id for row in reference),
        )

    def deployment_history(self, args: DeploymentInput):
        symptom = args.symptom_at or self.snapshot.alert_at
        rows = [
            DeploymentObservation(
                record=row,
                seconds_before_symptom=(symptom - row.observed_at).total_seconds(),
            )
            for row in self._rows(args)
            if row.source == "deployments" or row.evidence_type == "configuration"
        ]
        return (
            rows,
            {
                "warnings": ("Temporal proximity alone does not establish causation.",),
            },
            (),
        )

    def dependency_inspection(self, args: DependencyInput):
        edges = [
            row
            for row in self.records
            if row.evidence_type == "dependency" and args.start <= row.observed_at < args.end
        ]
        upstream = {row.attributes.peer for row in edges if row.service == args.service}
        downstream = {row.service for row in edges if row.attributes.peer == args.service}
        affected = set(downstream)
        for _ in self.snapshot.services:
            affected.update(row.service for row in edges if row.attributes.peer in affected)
        observations = [
            DependencyObservation(record=row, upstream=row.attributes.peer, downstream=row.service)
            for row in edges
            if row.service == args.service or row.attributes.peer == args.service
        ]
        health = tuple(
            HealthObservation(
                observed_at=self.snapshot.alert_at,
                service=state.service,
                process_healthy=state.process_healthy,
                connected=state.connected,
            )
            for state in self.snapshot.services
            if state.service in upstream | downstream | {args.service}
        )
        return (
            observations,
            {
                "upstream": tuple(sorted(upstream)),
                "downstream": tuple(sorted(downstream)),
                "potentially_affected": tuple(sorted(affected)),
                "observed_health": health,
                "warnings": ("Snapshot health is observed; downstream impact is inferred.",),
            },
            tuple(
                row.evidence_id
                for row in edges
                if row.service in affected and row.attributes.peer in affected | {args.service}
            ),
        )

    def security_event_correlation(self, args: SecurityInput):
        observations = []
        seconds = args.bucket_minutes * 60
        for row in self._rows(args):
            attrs = row.attributes
            if (
                row.source != "security_events"
                and row.evidence_type != "authentication_log"
                and not (row.source == "logs" and attrs.code == "cross_check")
            ):
                continue
            if args.event_type and args.event_type not in (row.evidence_type, attrs.event_type):
                if not (
                    args.event_type == "authentication"
                    and row.evidence_type == "authentication_log"
                ):
                    continue
            if args.subject is not None and args.subject != attrs.subject:
                continue
            bucket = (int(row.observed_at.timestamp()) // seconds) * seconds
            perspective = {
                "alert": "signal",
                "observation": "signal",
                "cross_check": "cross_check",
            }.get(attrs.code, "context")
            observations.append(
                SecurityObservation(
                    record=row,
                    bucket_start=datetime.fromtimestamp(bucket, UTC),
                    subject=attrs.subject,
                    perspective=perspective,
                )
            )
        return (
            observations,
            {
                "warnings": (
                    "Group by service, subject and bucket. Missing subject means unknown.",
                ),
            },
            (),
        )

    def recovery_simulation(self, args: PreviewInput):
        simulator = FixtureRecovery(self.snapshot)
        request = RecoveryPreview(
            snapshot_id=simulator.snapshot_id,
            actions=args.actions,
            dependencies=args.dependencies,
        )
        preview = simulator.preview_transition(request)
        observations = [
            RecoveryObservation(
                action=RecoveryAction.model_validate(result.action.model_dump()),
                outcome=result.status,
                detail=result.detail,
                expected_field=RULES[result.action.kind].flag,
                expected_value=RULES[result.action.kind].value,
                potential_side_effect=RULES[result.action.kind].side_effect,
            )
            for result in preview.outcomes
        ]
        return observations, {"recovery_status": preview.status}, ()


def summarize(values):
    if not values:
        return Statistics(count=0)
    return Statistics(
        count=len(values),
        mean=mean(values),
        minimum=min(values),
        maximum=max(values),
        sample_stdev=stdev(values) if len(values) > 1 else None,
    )
