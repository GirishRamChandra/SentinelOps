import json
from pathlib import Path

from sentinelops.agents.provider import ScriptedProvider
from sentinelops.evaluation.arms import ARMS, BaselineWorkflow
from sentinelops.evaluation.metrics import aggregate, paired, percentile, score
from sentinelops.observability.tool_audit import SQLiteToolAudit
from sentinelops.orchestration.workflow import InvestigationWorkflow
from sentinelops.simulation.runtime import load_snapshot

ROOT = Path(__file__).resolve().parents[1]


def test_all_development_arm_paths_and_context_isolation(tmp_path):
    data = ROOT / "data"
    ids = json.loads((data / "evaluator/development.json").read_bytes())
    assert len(ids) == 24
    audit = SQLiteToolAudit(tmp_path / "evaluation.sqlite")
    for case_id in ids:
        snapshot = load_snapshot((data / "runtime" / f"{case_id}.json").read_bytes())
        fixed = {"candidate": None, "recovery": {"summary": "No justified action."}}
        adaptive = [
            {
                "choice": "tool",
                "summary": "Read.",
                "tool": {
                    "name": tool,
                    "service": snapshot.alert_service,
                },
            }
            for tool in ("log_search", "dependency_inspection")
        ] + [{"choice": "abstain", "summary": "Mock check."}]
        reports = []
        for index, arm in enumerate(ARMS):
            provider = ScriptedProvider([] if index == 0 else [fixed] if index == 1 else adaptive)
            engine = (
                InvestigationWorkflow(provider, audit)
                if index == 4
                else BaselineWorkflow(provider, audit, arm)
            )
            run = engine.run(snapshot)
            reports.append(run)
            assert run.status in {"diagnosed", "abstained"}
            assert run.scenario_id == case_id
            for _, context, _, _ in provider.calls:
                assert not {"root_cause", "expected_recovery", "split"} & set(context)
                assert all(
                    row["evidence_id"] in {item.evidence_id for item in snapshot.records}
                    for row in context["evidence"]
                )
        assert len({report.alert.run_id for report in reports}) == 5
        assert {row.evidence_id for row in reports[0].evidence} == {
            row.evidence_id for row in reports[1].evidence
        }
        assert len(reports[0].model_calls) == 0 and len(reports[1].model_calls) == 1


def test_evaluation_missing_denominators_and_failed_vs_abstained():
    from sentinelops.evaluation.annotations import Annotation

    label = Annotation(
        snapshot_id="a",
        split="development",
        template="x",
        family="identity",
        category="unknown",
        root_cause="unknown",
        severity="low",
        complexity="insufficient",
        relevant_ids=(),
        supporting_ids=(),
        contradictory_ids=(),
        expected_recovery=(),
        invalid_recovery=({"kind": "restart_service", "service": "backend"},),
        abstain=True,
        success_conditions=(),
    )
    base = {"arm": ARMS[0], "reason": "test"}
    one = score({**base, "status": "failed"}, label)
    two = score({**base, "status": "abstained"}, label)
    stats = aggregate([one, two], 3)
    assert stats["failed"] == 1 and stats["incomplete"] == 1
    assert stats["exact_cause"]["rate"] is None
    assert stats["correct_abstention"] == {"n": 1, "d": 2, "rate": 0.5}
    assert stats["preview_success"]["rate"] is None


def test_paired_resampling_and_exact_test_use_matched_incidents():
    rows = [
        {"scenario_id": scenario, "arm": arm, "answered": result, "answerable": True}
        for scenario, a, b in (("x", True, False), ("y", False, False), ("z", True, False))
        for arm, result in (("full", a), ("base", b))
    ]
    rows.append({"scenario_id": "unmatched", "arm": "base", "answered": True, "answerable": True})
    result = paired(rows, "full", "base", "answered")
    assert result["pairs"] == 3 and result["difference"] == 2 / 3
    assert result["mcnemar_exact_p"] == 0.5
    assert percentile([2, 4], 0.95) == 3.9
