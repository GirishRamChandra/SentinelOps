"""Curator entry point. Runtime components consume only the runtime view."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random

from sentinelops.evaluation.annotations import Annotation, SuccessCondition
from sentinelops.simulation.runtime import RULES, FixtureRecovery
from sentinelops.simulation.schemas import DEPENDENCIES, Attributes, Record, ServiceState, Snapshot
from sentinelops.tools.contracts import RecoveryAction, RecoveryPreview

CATALOG = Path(__file__).with_name("scenario_catalog.txt")
SEED = 20261129
BASE_TIME = datetime(2026, 1, 1, 12, tzinfo=UTC)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build_case(index, row, seed):
    family, split, category, service, severity, complexity, kinds, *narrative = row
    signal, support, contrary, cause = narrative
    rng = Random(f"{seed}:{index}")
    case_id = digest(f"{seed}:scenario:{index}".encode())[:24]
    time = BASE_TIME + timedelta(days=index, minutes=rng.randrange(120))
    actions = tuple(
        RecoveryAction(kind=kind, service=service) for kind in kinds.split(",") if kind != "-"
    )
    initial = {RULES[action.kind].flag: not RULES[action.kind].value for action in actions}
    # Topology variants are preassigned by catalog family group.
    variant = ((index - 1) // 6) * 2 + ((index - 1) % 6 >= 4)
    optional_edges = (
        ("monitor", "auth"),
        ("monitor", "cache"),
        ("monitor", "worker"),
        ("monitor", "database"),
    )
    disabled_edges = {edge for bit, edge in enumerate(optional_edges) if variant & (1 << bit)}
    states = tuple(
        ServiceState(
            service=name,
            dependencies=tuple(peer for peer in deps if (name, peer) not in disabled_edges),
            critical=name in {"gateway", "auth", "database"},
            **(initial if name == service else {}),
        )
        for name, deps in DEPENDENCIES.items()
    )
    records = []

    def add(offset, source, kind, target, observation, **attrs):
        record = Record(
            source=source,
            evidence_type=kind,
            service=target,
            observed_at=time + timedelta(minutes=offset),
            observation=observation,
            evidence_id=digest(f"{case_id}:{len(records)}".encode())[:24],
            attributes=Attributes(**attrs),
        )
        records.append(record)
        return record.evidence_id

    for state in states:
        for peer in state.dependencies:
            add(
                -50,
                "dependencies",
                "dependency",
                state.service,
                "Known upstream",
                code="topology",
                peer=peer,
            )
    for offset in (-40, -20, -4):
        for target in dict.fromkeys((service, "monitor")):
            for kind, unit, bounds in (
                ("cpu", "%", (18, 32)),
                ("memory", "%", (31, 42)),
                ("latency", "ms", (30, 57)),
                ("errors", "%", (0, 1)),
            ):
                value = rng.randint(*bounds)
                if offset == -4 and target == service and family == "resources":
                    value = {"cpu": 87, "memory": 89, "latency": 420, "errors": 12}[kind]
                add(
                    offset,
                    "metrics",
                    kind,
                    target,
                    "Aggregated sample",
                    code="sample",
                    value=value,
                    unit=unit,
                )
    if service in {"worker", "gateway"}:
        for offset, depth in ((-39, 4), (-8, 85 if family == "resources" else 6)):
            add(
                offset,
                "metrics",
                "queue",
                service,
                "Queued work sample",
                code="sample",
                value=depth,
                unit="requests",
            )
    add(-33, "deployments", "deployment", "deploy", "Inventory revision recorded", code="inventory")
    if family == "deployment" and actions:
        add(
            -15,
            "deployments",
            "deployment",
            service,
            "Staged revision activated",
            code="activation",
        )
    configuration = family in {"deployment", "policy"} or category in {
        "configuration",
        "expired_credentials",
        "revoked_credentials",
    }
    if configuration and actions:
        add(
            -14,
            "security_events",
            "configuration",
            service,
            "Active revision changed",
            code="revision",
            event_type="policy_change",
        )
    add(-24, "logs", "application_log", "backend", "Routine probe completed", code="probe")
    if index % 3 == 0:
        add(-22, "logs", "application_log", "monitor", "Synthetic batch heartbeat", code="probe")
    add(
        -26,
        "security_events",
        "network",
        service,
        "Network summary window closed",
        code="peer_summary",
        subject="peer-group-01",
        value=rng.randint(12, 48),
        unit="flows",
        event_type="authorization",
    )
    add(
        -25,
        "logs",
        "authentication_log",
        "auth",
        "Synthetic session summary",
        code="session_summary",
        subject="principal-01",
        value=rng.randint(2, 9),
        unit="sessions",
    )
    first = add(-10, "logs", "application_log", service, signal, code="observation")
    source, kind = {
        "identity": ("logs", "authentication_log"),
        "policy": ("security_events", "configuration"),
        "deployment": ("logs", "application_log"),
    }.get(family, ("logs", "application_log"))
    if category == "network_anomaly":
        source, kind = "security_events", "network"
    second = add(
        -7,
        source,
        kind,
        service,
        support,
        code="review",
        event_type="policy_change" if source == "security_events" else None,
    )
    counter = add(-3, "logs", "application_log", service, contrary, code="cross_check")
    event = "authentication" if family == "identity" else "authorization"
    add(
        -1,
        "security_events",
        "security_alert",
        service,
        "Synthetic review alert opened",
        code="alert",
        event_type=event,
    )
    snapshot = Snapshot(
        snapshot_id=case_id,
        alert_at=time,
        alert_service=service,
        alert_summary=f"Monitoring flagged {service} for review.",
        services=states,
        records=tuple(sorted(records, key=lambda record: record.observed_at)),
    )
    annotation = Annotation(
        snapshot_id=case_id,
        split="development" if split == "d" else "held_out",
        template=digest(f"{family}:{support}".encode())[:24],
        family=family,
        category=category,
        root_cause=cause,
        severity=severity,
        complexity=complexity,
        relevant_ids=(first, second, counter),
        supporting_ids=(first, second),
        contradictory_ids=(counter,),
        expected_recovery=actions,
        invalid_recovery=(RecoveryAction(kind="isolate_service", service="database"),),
        abstain=complexity == "insufficient",
        success_conditions=tuple(
            SuccessCondition(
                service=service, flag=RULES[action.kind].flag, value=RULES[action.kind].value
            )
            for action in actions
        ),
    )
    return snapshot, annotation


def build_dataset(seed=SEED):
    rows = (line for line in CATALOG.read_text().splitlines() if line and not line.startswith("#"))
    cases = [build_case(index, line.split("|"), seed) for index, line in enumerate(rows, 1)]
    validate_dataset(cases)
    return cases


def validate_dataset(cases):
    labels = [annotation for _, annotation in cases]
    assert Counter(row.split for row in labels) == {"development": 24, "held_out": 12}
    assert len({row.snapshot_id for row in labels}) == len(cases)
    assert len({row.template for row in labels}) == len(cases)
    assert all(
        Counter(row.split for row in labels if row.family == family)
        == {"development": 4, "held_out": 2}
        for family in {row.family for row in labels}
    )
    ids = set()
    signatures = {}
    topology_groups = {}
    for snapshot, annotation in cases:
        assert snapshot.snapshot_id == annotation.snapshot_id
        topology = tuple((service.service, service.dependencies) for service in snapshot.services)
        assert topology_groups.setdefault(topology, annotation.split) == annotation.split
        signature = tuple(
            row.observation
            for row in snapshot.records
            if row.attributes.code in {"observation", "review", "cross_check"}
        )
        assert signature not in signatures
        tokens = set(" ".join(signature).casefold().split())
        for other_tokens, other_split in signatures.values():
            if annotation.split != other_split:
                similarity = len(tokens & other_tokens) / len(tokens | other_tokens)
                assert similarity < 0.75, "near-duplicate narrative across splits"
        signatures[signature] = tokens, annotation.split
        current = {row.evidence_id for row in snapshot.records}
        assert not current & ids
        ids |= current
        assert set(annotation.relevant_ids) <= current
        visible = snapshot.model_dump_json()
        assert not set(json.loads(visible)) & (set(type(annotation).model_fields) - {"snapshot_id"})
        assert annotation.template not in visible
        assert annotation.root_cause.casefold() not in visible.casefold()
        assert all(row.kind not in visible for row in annotation.expected_recovery)
        simulator = FixtureRecovery(snapshot)
        if annotation.expected_recovery:
            plan = RecoveryPreview(
                snapshot_id=simulator.snapshot_id, actions=annotation.expected_recovery
            )
            assert simulator.preview(plan).passed
            result = simulator.preview_transition(plan)
            states = {state.service: state for state in result.services}
            assert result.status == "applied"
            assert all(
                getattr(states[condition.service], condition.flag) == condition.value
                for condition in annotation.success_conditions
            )
        invalid = RecoveryPreview(
            snapshot_id=simulator.snapshot_id, actions=annotation.invalid_recovery
        )
        assert not simulator.preview(invalid).passed


def serialize(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def dataset_files(cases):
    files = {}
    for snapshot, annotation in cases:
        files[f"runtime/{snapshot.snapshot_id}.json"] = serialize(snapshot.model_dump(mode="json"))
        files[f"evaluator/{snapshot.snapshot_id}.json"] = serialize(
            annotation.model_dump(mode="json")
        )
    for split in ("development", "held_out"):
        files[f"evaluator/{split}.json"] = serialize(
            sorted(row.snapshot_id for _, row in cases if row.split == split)
        )
    files["manifest.json"] = serialize(
        {
            "schema_version": 1,
            "sha256": {path: digest(data) for path, data in sorted(files.items())},
        }
    )
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    files = dataset_files(build_dataset())
    if args.verify:
        expected = set(files) - {"manifest.json"}
        actual = {
            path.relative_to(args.output).as_posix()
            for folder in ("runtime", "evaluator")
            for path in (args.output / folder).rglob("*")
            if path.is_file()
        }
        if actual != expected:
            raise SystemExit("Frozen dataset contains missing or unexpected files")
    if args.verify:
        manifest = json.loads((args.output / "manifest.json").read_bytes())
        if manifest != json.loads(files["manifest.json"]):
            raise SystemExit("Manifest does not match reproducible generation")
        for relative, expected_digest in manifest["sha256"].items():
            if digest((args.output / relative).read_bytes()) != expected_digest:
                raise SystemExit(f"Checksum mismatch for {relative}")
    for name, data in files.items():
        path = args.output / name
        if args.verify:
            if path.read_bytes() != data:
                raise SystemExit(f"Checksum mismatch for {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(f"{len(files) - 1} dataset files {'verified' if args.verify else 'generated'}")


if __name__ == "__main__":
    main()
