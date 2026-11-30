import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from sentinelops.evaluation.annotations import Annotation
from sentinelops.simulation.runtime import FixtureDiagnostics, load_snapshot
from sentinelops.simulation.schemas import DEPENDENCIES
from sentinelops.tools.contracts import DeploymentHistory, LogSearch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def cases():
    files = sorted((DATA / "runtime").glob("*.json"))
    return [
        (
            load_snapshot(path.read_bytes()),
            Annotation.model_validate_json((DATA / "evaluator" / path.name).read_bytes()),
        )
        for path in files
    ]


def test_split_and_id_integrity(cases):
    assert Counter(label.split for _, label in cases) == {"development": 24, "held_out": 12}
    development, holdout = (
        set(json.loads((DATA / "evaluator" / f"{name}.json").read_bytes()))
        for name in ("development", "held_out")
    )
    assert not development & holdout
    topologies = {
        split: {
            tuple((service.service, service.dependencies) for service in snapshot.services)
            for snapshot, label in cases
            if label.split == split
        }
        for split in ("development", "held_out")
    }
    assert not topologies["development"] & topologies["held_out"]
    assert len({label.template for _, label in cases}) == 36
    assert development == {s.snapshot_id for s, label in cases if label.split == "development"}
    assert holdout == {s.snapshot_id for s, label in cases if label.split == "held_out"}
    ids = [row.evidence_id for snapshot, _ in cases for row in snapshot.records]
    assert len(ids) == len(set(ids))


def test_topology_timestamps_and_evidence_references(cases):
    for snapshot, annotation in cases:
        assert {service.service for service in snapshot.services} == DEPENDENCIES.keys()
        assert all(
            set(service.dependencies) <= set(DEPENDENCIES[service.service])
            for service in snapshot.services
        )
        assert snapshot.snapshot_id == annotation.snapshot_id
        evidence = {row.evidence_id: row for row in snapshot.records}
        assert set(annotation.relevant_ids) <= evidence.keys()
        assert all(row.observed_at <= snapshot.alert_at for row in evidence.values())


def test_runtime_rejects_evaluator_fields_and_invalid_service(cases):
    snapshot, label = cases[0]
    with pytest.raises(ValidationError):
        load_snapshot(label.model_dump_json().encode())
    payload = snapshot.model_dump(mode="json")
    payload["records"][0]["service"] = "external"
    with pytest.raises(ValidationError):
        load_snapshot(json.dumps(payload).encode())
    payload = snapshot.model_dump(mode="json")
    payload["records"][0]["attributes"]["expected_recovery"] = []
    with pytest.raises(ValidationError):
        load_snapshot(json.dumps(payload).encode())


def test_diagnostics_scope_literal_filter_and_label_isolation(cases):
    snapshot, annotation = cases[0]
    start, end = snapshot.records[0].observed_at, snapshot.alert_at
    runtime = FixtureDiagnostics(snapshot)
    query = LogSearch(service=snapshot.alert_service, contains="observation", start=start, end=end)
    results = runtime.query(query)
    assert results
    assert all(result.source == "logs" and result.service == query.service for result in results)
    assert runtime.query(query.model_copy(update={"contains": ".*"})) == ()
    with pytest.raises(ValidationError):
        runtime.query(DeploymentHistory(start=start, end=end, service="external"))
    for result in results:
        serialized = result.model_dump_json()
        assert annotation.root_cause not in serialized
        assert "expected_recovery" not in serialized
        assert "supporting_ids" not in serialized


def test_manifest_digests_and_reproducibility(tmp_path):
    command = [sys.executable, str(ROOT / "scripts/generate_dataset.py")]
    subprocess.run([*command, "--output", str(tmp_path)], check=True, cwd=ROOT)
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    assert (tmp_path / "manifest.json").read_bytes() == (DATA / "manifest.json").read_bytes()
    assert len(manifest["sha256"]) == 74
    for relative, expected in manifest["sha256"].items():
        frozen = (DATA / relative).read_bytes()
        assert hashlib.sha256(frozen).hexdigest() == expected
        assert (tmp_path / relative).read_bytes() == frozen
    subprocess.run([*command, "--verify", "--output", str(tmp_path)], check=True, cwd=ROOT)
    first = tmp_path / next(iter(manifest["sha256"]))
    first.write_bytes(first.read_bytes() + b" ")
    failure = subprocess.run(
        [*command, "--verify", "--output", str(tmp_path)], cwd=ROOT, capture_output=True
    )
    assert failure.returncode
    assert b"Checksum mismatch" in failure.stderr


def test_diagnostic_views_match_snapshot_projection(cases):
    from sentinelops.simulation.runtime import METRICS
    from sentinelops.tools.contracts import (
        DependencyInspection,
        MetricAnalysis,
        SecurityCorrelation,
    )

    checked_sources = set()
    for snapshot, annotation in cases:
        diagnostics = FixtureDiagnostics(snapshot)
        for row in snapshot.records:
            if row.source in checked_sources:
                continue
            common = {"start": row.observed_at, "end": snapshot.alert_at, "service": row.service}
            match row.source:
                case "metrics":
                    metric = next(key for key, kind in METRICS.items() if kind == row.evidence_type)
                    query = MetricAnalysis(**common, metric=metric)
                case "dependencies":
                    query = DependencyInspection(**common)
                case "deployments":
                    query = DeploymentHistory(**common)
                case "security_events":
                    query = SecurityCorrelation(**common, event_type=row.attributes.event_type)
                case "logs":
                    query = LogSearch(**common, contains=row.observation)
            returned = diagnostics.query(query)
            assert row.evidence_id in {result.evidence_id for result in returned}
            assert all(annotation.root_cause not in result.observation for result in returned)
            checked_sources.add(row.source)
    assert checked_sources == {"metrics", "dependencies", "deployments", "security_events", "logs"}
