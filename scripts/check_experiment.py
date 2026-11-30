"""Audit experiment completeness, isolation and comparison budgets without labels."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from run_experiment import LIVE_DEVELOPMENT

from sentinelops.evaluation.arms import ARMS
from sentinelops.orchestration.workflow_state import Limits

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "e0c30bd73f5c622d04a97c107a14fbf8545a163462a4d42de8c7102cba3618f2"
PRESERVED = {
    "investigation_demo_traces.json": (
        "32f4ac9953d5f438648708b0bff37c66692b1cb3050bfcefe4f5705d43ecaf8a"
    ),
    "task_05_development_traces.json": (
        "3cb8e55d26c04811fdf3e9295ad36e46d8daba2566c0665a64bd3471c832f194"
    ),
    "task_06_safety_traces.json": (
        "8116e68d410ae175b8c20e999d770a49c1ed617ec0ee95b60a9ee318f4e5dee6"
    ),
    "task_05_pre_gap_guard_traces.json": (
        "b27276665361afae465a8a69c849eb2f687d89e0abeabb1bd5eb2f46241f09c8"
    ),
    "task_05_pilot_traces.json": (
        "482eff11e90f4032510e2f2bfd0da979f9033dcb768695a77143ed1938d1e55f"
    ),
    "task_05_comparison.json": ("07118d4050afab04ab03159339078aa271a632705be63f3bc95d84b373a9c7aa"),
    "investigation_recovery_probe.json": (
        "60df1a345ffbd0b0bb071aafba5b40686adb368ac99b041f92c4212297235994"
    ),
    "investigation_demo_development_history.json": (
        "9440918703a35f7f2efb2051fc6ab6f4b825749c3d09292d8c571f6014a54610"
    ),
}


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dataset_audit():
    data = ROOT / "data"
    manifest = data / "manifest.json"
    assert checksum(manifest) == MANIFEST
    files = json.loads(manifest.read_bytes())["sha256"]
    assert len(files) == 74
    assert all(checksum(data / file) == digest for file, digest in files.items())
    dev, held = (
        json.loads((data / "evaluator" / f"{split}.json").read_bytes())
        for split in ("development", "held_out")
    )
    assert len(dev) == 24 and len(held) == 12 and len(set(dev) | set(held)) == 36
    assert (
        sum(
            len(json.loads(path.read_bytes())["records"])
            for path in (data / "runtime").glob("*.json")
        )
        == 1596
    )
    assert all(checksum(ROOT / "reports" / file) == digest for file, digest in PRESERVED.items())


def audit_split(root, split, partial):
    ids = json.loads((ROOT / "data/evaluator" / f"{split}.json").read_bytes())
    if split == "development":
        ids = ids[:LIVE_DEVELOPMENT]
    limits = Limits()
    seen = set()
    counts = Counter()
    frozen = checksum(root / "freeze.json") if split == "held_out" else None
    for case in ids:
        case_dir = root / split / case
        if not case_dir.is_dir() and partial:
            continue
        snapshot = json.loads((root / "staged" / split / f"{case}.json").read_bytes())
        evidence = {row["evidence_id"] for row in snapshot["records"]}
        fixed_packets = []
        for index, arm in enumerate(ARMS, 1):
            directory = case_dir / str(index)
            path = directory / "result.json"
            if not path.is_file() and partial:
                continue
            record = json.loads(path.read_bytes())
            assert (record["scenario_id"], record["arm"]) == (case, arm)
            if frozen is not None:
                assert record["configuration_sha256"] == frozen
            counts[record["status"]] += 1
            attempt = directory / record["attempt"]
            assert (attempt / "started.json").exists()
            report = record.get("report")
            if not report:
                assert record["status"] == "failed" and (attempt / "error.json").exists()
                counts["harness_error"] += 1
                continue
            assert report["alert"]["run_id"] not in seen
            seen.add(report["alert"]["run_id"])
            assert report["alert"]["summary"] == snapshot["alert_summary"]
            collected = {row["evidence_id"] for row in report["evidence"]}
            assert collected <= evidence
            for field in ("expected_recovery", "root_cause", "split"):
                assert field not in report
            calls = len(report["model_calls"])
            assert calls == len(list(attempt.glob("model-*.json")))
            assert calls <= (0 if index == 1 else 1 if index == 2 else limits.model_calls)
            assert report["tool_attempts"] <= limits.tool_calls
            assert report["investigation_rounds"] <= limits.investigation_rounds
            assert report["verification_cycles"] <= limits.verification_cycles
            if index < 5:
                assert not report["reviews"]
            if index <= 2:
                fixed_packets.append(collected)
            safety = record.get("safety") or {}
            session = safety.get("session") or {}
            if session.get("result"):
                assert session["result"]["approved_by"]
                assert any(event["event"] == "approval_approved" for event in safety["timeline"])
                assert session["request"]["binding"]["scenario_id"] == case
                if safety.get("challenges"):
                    assert safety["state_unchanged_after_challenges"]
                    assert "unexpectedly_accepted" not in safety["challenges"].values()
        if len(fixed_packets) == 2:
            assert fixed_packets[0] == fixed_packets[1]
    terminal = sum(counts[key] for key in ("diagnosed", "abstained", "failed"))
    assert partial or terminal == len(ids) * len(ARMS)
    return {"terminal": terminal, "planned": len(ids) * len(ARMS), **counts}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("development", "held_out"))
    parser.add_argument("--root", type=Path, default=ROOT / "results/task_07")
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    dataset_audit()
    stats = audit_split(args.root, args.split, args.partial)
    print(json.dumps(stats, sort_keys=True))
    if not args.partial and stats.get("harness_error"):
        raise SystemExit("Unexpected acquisition failure requires review before advancing.")


if __name__ == "__main__":
    main()
