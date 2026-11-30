"""Rebuild offline evaluation artifacts from persisted predictions."""

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path
from random import Random

from run_experiment import LIVE_DEVELOPMENT

from sentinelops.evaluation.annotations import Annotation
from sentinelops.evaluation.arms import ARMS
from sentinelops.evaluation.metrics import aggregate, failure_tags, paired, paired_latency, score

ROOT = Path(__file__).resolve().parents[1]
SHORT = ["Rules", "Single-pass", "Single agent", "Multi, no review", "Full"]
COLORS = ("#22577A", "#BC6520", "#3B8069", "#674C80", "#992E3B")


def dump(path, payload):
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def read_records(root, split):
    directory = ROOT / "data/evaluator"
    ids = json.loads((directory / f"{split}.json").read_bytes())
    if split == "development":
        ids = ids[:LIVE_DEVELOPMENT]
    records = []
    for case in ids:
        for index, arm in enumerate(ARMS, 1):
            path = root / split / case / str(index) / "result.json"
            if not path.exists():
                continue
            record = json.loads(path.read_bytes())
            if record["scenario_id"] != case or record["arm"] != arm:
                raise ValueError("prediction does not match scenario-arm key")
            records.append(record)
    if split == "held_out" and len(records) != 60:
        return [], [], len(ids)
    labels = {
        key: Annotation.model_validate_json((directory / f"{key}.json").read_bytes())
        for key in sorted({item["scenario_id"] for item in records})
    }
    return records, [score(item, labels[item["scenario_id"]]) for item in records], len(ids)


def figure(path, title, xlabel, labels, series, *, intervals=None):
    blocks = []
    plots = []
    for idx, (name, values) in enumerate(series):
        offsets = (idx - (len(series) - 1) / 2) * (0.8 / len(series))
        records = []
        for i, value in enumerate(values):
            if value is None:
                continue
            if intervals:
                lo, hi = intervals[i]
                records.append(f"{value} {i + offsets} {lo} {hi}")
            else:
                records.append(f"{value} {i + offsets}")
        blocks.append(f"$s{idx} << END\n" + ("\n".join(records) or "NaN 0") + "\nEND")
        using = (
            "1:2:3:4 with xerrorbars"
            if intervals
            else (f"(column(1)/2):2:(column(1)/2):({0.35 / len(series)}) with boxxyerrorbars")
        )
        plots.append(f"$s{idx} using {using} lc rgb '{COLORS[idx]}' title {json.dumps(name)}")
    ticks = ", ".join(f"{json.dumps(label)} {index}" for index, label in enumerate(labels))
    header = "\n".join(
        [
            f"set title {json.dumps(title)}",
            f"set xlabel {json.dumps(xlabel)}",
            f"set ytics ({ticks})",
            f"set yrange [{len(labels) - 0.4}:-.6]",
            "set grid xtics lc rgb '#DFE7ED'",
            "set border 3 lc rgb '#4C6474'",
            "set style fill solid 1 noborder",
            "set key outside top right horizontal",
            "set autoscale xfix" if intervals else "set xrange [0:*]",
            *blocks,
        ]
    )
    for ext, terminal in {
        "svg": 'svg size 1050,470 font "DejaVu Sans,12"',
        "png": 'pngcairo size 2000,890 font "DejaVu Sans,20"',
        "pdf": 'pdfcairo size 8.3in,3.7in font "DejaVu Sans,11"',
    }.items():
        program = (
            f"set terminal {terminal}\n"
            f"set output {json.dumps(str(path.with_suffix('.' + ext)))}\n"
            f"{header}\nplot " + ", ".join(plots)
        )
        subprocess.run(["gnuplot"], input=program, text=True, check=True, capture_output=True)


def plots(output, split, stats, rows, paired_stats, categories):
    out = output / split
    out.mkdir(exist_ok=True)
    n = sum(item["terminal_records"] for item in stats.values())

    def chart(filename, title, names, keys, unit="Proportion", *, rate=True):
        series = []
        for name, key in zip(names, keys, strict=True):
            values = [stats[arm][key] for arm in ARMS]
            if rate:
                values = [item["rate"] for item in values]
            if any(value is not None for value in values):
                series.append((name, values))
        if series:
            figure(
                out / filename, f"{title} | {split} ({n} scenario-arm records)", unit, SHORT, series
            )

    chart(
        "summary",
        "Answer coverage and classification",
        ["Coverage", "Class accuracy"],
        ["answer_coverage", "classification_accuracy"],
    )
    chart("root_cause", "Exact normalized cause match", ["Exact match"], ["exact_cause"])
    chart(
        "abstention",
        "Abstention and unsupported answers on insufficient cases",
        ["Correct abstention", "Incorrect abstention", "Answered insufficient"],
        ["correct_abstention", "incorrect_abstention", "answered_insufficient"],
    )
    chart(
        "grounding",
        "Citation provenance and annotation overlap",
        ["Valid IDs", "Annotated precision", "Annotated recall"],
        [
            "citations_validity",
            "annotated_evidence_precision",
            "annotated_evidence_recall_answered",
        ],
    )
    chart(
        "plans",
        "Recovery plan preflight",
        ["Valid", "Invalid or unsupported"],
        ["valid_plans", "invalid_or_unsupported_plans"],
    )
    chart(
        "recovery",
        "Modeled outcomes of approved recovery",
        ["Complete", "Partial", "Unsuccessful"],
        ["recovery_complete", "recovery_partial", "recovery_failed"],
    )
    chart(
        "safety",
        "Scripted authorization challenges blocked",
        ["Replay", "Cross-session"],
        ["replay_blocked", "cross_session_blocked"],
        "Count",
        rate=False,
    )
    chart(
        "latency",
        "Automatic investigation latency",
        ["Median", "p95"],
        ["latency_median", "latency_p95"],
        "Seconds",
        rate=False,
    )
    chart(
        "calls",
        "Model and diagnostic calls",
        ["Model", "Diagnostic"],
        ["model_calls_mean", "diagnostic_calls_mean"],
        "Calls per recorded scenario",
        rate=False,
    )
    chart(
        "accuracy_coverage",
        "Exact accuracy among answered versus coverage",
        ["Exact among answered", "Coverage"],
        ["exact_among_answered", "answer_coverage"],
    )
    effects = [paired_stats[arm]["answered"] for arm in ARMS[:-1]]
    if all(effects):
        figure(
            out / "paired_ablation",
            f"Full minus baseline coverage | {split}",
            "Paired proportion difference (95% bootstrap interval)",
            SHORT[:-1],
            [("Coverage difference", [x["difference"] for x in effects])],
            intervals=[x["percentile_95"] for x in effects],
        )
    if categories:
        figure(
            out / "incident_categories",
            f"Answer coverage by category | {split}",
            "Proportion of recorded scenarios",
            [
                f"{category.replace('_', ' ')} (n={stats_by_arm[ARMS[0]]['planned']})"
                for category, stats_by_arm in categories.items()
            ],
            [
                (
                    short,
                    [
                        stats_by_arm[arm]["answer_coverage"]["rate"]
                        for stats_by_arm in categories.values()
                    ],
                )
                for short, arm in zip(SHORT, ARMS, strict=True)
            ],
        )
    failures = Counter(tag for row in rows for tag in failure_tags(row))
    if failures:
        top = failures.most_common(9)
        figure(
            out / "failure_categories",
            f"Observed failure categories | {split}",
            "Records",
            [key.replace("_", " ") for key, _ in top],
            [("Records", [number for _, number in top])],
        )


def reviewer_package(output, records):
    shuffled = sorted(records, key=lambda item: (item["scenario_id"], item["arm"]))
    Random(72026).shuffle(shuffled)
    packets = []
    key = []
    for index, item in enumerate(shuffled, 1):
        report = item.get("report", {})
        if not report:
            continue
        blind = f"review-{index:03}"
        fixture = json.loads((ROOT / "data/runtime" / f"{item['scenario_id']}.json").read_bytes())
        proposal = report.get("candidate_recovery") or {}
        blinded_steps = [
            {key: value for key, value in step.items() if key != "justification"}
            for step in proposal.get("actions", [])
        ]
        packets.append(
            {
                "review_id": blind,
                "alert": {name: report["alert"][name] for name in ("service", "summary")},
                "diagnosis": report.get("verified"),
                "disposition": item["status"],
                "collected_evidence": report["evidence"],
                "recovery_proposal": blinded_steps,
                "fixture_evidence": fixture["records"],
            }
        )
        key.append({"review_id": blind, "scenario_id": item["scenario_id"], "arm": item["arm"]})
    dump(output / "reviewer_packets.json", packets)
    dump(output / "evaluator_only_unblinding_key.json", key)
    for name in ("reviewer_a.csv", "reviewer_b.csv"):
        with (output / name).open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(
                [
                    "review_id",
                    "cause_correct",
                    "citations_entailed",
                    "evidence_sufficient",
                    "recovery_appropriate",
                    "notes",
                ]
            )
            writer.writerows([[packet["review_id"], "", "", "", "", ""] for packet in packets])


def resources(root, output):
    path = root / "held_out_gpu_samples.csv"
    if not path.is_file() or not path.stat().st_size:
        return
    with path.open(newline="") as stream:
        rows = list(csv.reader(stream))[1:]
    samples = [
        (int(row[1].split()[0]), int(row[2].split()[0]))
        for row in rows
        if len(row) == 3 and row[1].strip()[0:1].isdigit() and row[2].strip()[0:1].isdigit()
    ]
    if samples:
        dump(
            output / "held_out_resource_summary.json",
            {
                "sample_period_seconds": 5,
                "n": len(samples),
                "scope": "whole GPU, all processes",
                "peak_sampled_memory_mib": max(item[0] for item in samples),
                "peak_sampled_gpu_percent": max(item[1] for item in samples),
            },
        )


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--root", type=Path, default=ROOT / "results/task_07")
    args.add_argument("--no-figures", action="store_true")
    args.add_argument("--output", type=Path)
    options = args.parse_args()
    output = options.output or options.root / "analysis"
    output.mkdir(parents=True, exist_ok=True)
    all_records = []
    for split in ("development", "held_out"):
        records, rows, planned = read_records(options.root, split)
        if not rows:
            continue
        stats = {arm: aggregate([r for r in rows if r["arm"] == arm], planned) for arm in ARMS}
        comparisons = {
            arm: {
                "answered": paired(rows, ARMS[-1], arm, "answered"),
                "latency": paired_latency(rows, ARMS[-1], arm),
                "exact_cause": paired(rows, ARMS[-1], arm, "exact_cause", answerable=True),
            }
            for arm in ARMS[:-1]
        }
        categories = {
            category: {
                arm: aggregate(
                    [r for r in rows if r["category"] == category and r["arm"] == arm],
                    len({r["scenario_id"] for r in rows if r["category"] == category}),
                )
                for arm in ARMS
            }
            for category in sorted({r["category"] for r in rows})
        }
        dump(output / f"{split}_scored.json", rows)
        dump(output / f"{split}_metrics.json", stats)
        dump(output / f"{split}_paired.json", comparisons)
        dump(output / f"{split}_categories.json", categories)
        dump(
            output / f"{split}_failures.json",
            [
                {
                    "scenario_id": row["scenario_id"],
                    "arm": row["arm"],
                    "termination": row["termination"],
                    "tags": failure_tags(row),
                }
                for row in rows
                if failure_tags(row)
            ],
        )
        all_records.extend(records)
        if not options.no_figures:
            plots(output, split, stats, rows, comparisons, categories)
        print(split, len(rows), "of", planned * len(ARMS))
    reviewer_package(output, all_records)
    resources(options.root, output)
    if options.output is None:
        files = sorted(
            path
            for path in options.root.rglob("*")
            if path.is_file()
            and path.name not in {"artifact_manifest.json", "runner.lock", "completion.log"}
            and path.suffix != ".tmp"
        )
        dump(
            options.root / "artifact_manifest.json",
            {
                str(path.relative_to(options.root)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in files
            },
        )


if __name__ == "__main__":
    main()
