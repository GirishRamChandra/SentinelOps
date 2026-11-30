"""Summarize the frozen synthetic corpus and export static SVG charts with Gnuplot."""

import json
import subprocess
from collections import Counter
from pathlib import Path
from statistics import median

from generate_dataset import SEED, dataset_files, serialize

from sentinelops.evaluation.annotations import Annotation
from sentinelops.simulation.runtime import load_snapshot

DATA = Path("data")
OUTPUT = Path("docs/figures")


def plot(filename, title, labels, series, xlabel="Synthetic scenario count"):
    colors = ("#1D6389", "#BB5B24")
    blocks = []
    commands = []
    height = max(350, len(labels) * 34 + 110)
    for index, (name, counts) in enumerate(series):
        rows = "\n".join(
            f"{counts.get(label, 0)} {position + index * 0.3} {json.dumps(label.replace('_', ' '))}"
            for position, label in enumerate(labels)
        )
        blocks.append(f"$series{index} << EOD\n{rows}\nEOD")
        commands.append(
            f"$series{index} using (column(1)/2):2:(column(1)/2):(0.13) "
            f"with boxxyerrorbars lc rgb '{colors[index]}' title {json.dumps(name)}"
        )
    ticks = ", ".join(
        f"{json.dumps(label.replace('_', ' '))} {position + (len(series) - 1) * 0.15}"
        for position, label in enumerate(labels)
    )
    maximum = max(max(counts.values(), default=0) for _, counts in series)
    script = "\n".join(
        [
            f'set terminal svg size 980,{height} font "DejaVu Sans,14"',
            f"set output {json.dumps(str(OUTPUT / filename))}",
            f"set title {json.dumps(title)} font ',19'",
            f"set xlabel {json.dumps(xlabel)}",
            f"set ytics ({ticks})",
            f"set xrange [0:{maximum * 1.12 + 1}]",
            f"set yrange [{len(labels) - 0.5}:-0.5]",
            "set grid xtics back lc rgb '#D9E3EC'",
            "set border 3 lc rgb '#526571'",
            "set style fill solid 1.0 noborder",
            "set key outside top right horizontal" if len(series) > 1 else "unset key",
            *blocks,
            "plot " + ", ".join(commands),
        ]
    )
    subprocess.run(["gnuplot"], input=script, text=True, check=True)


def main():
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    ids = sorted(Path(path).stem for path in manifest["sha256"] if path.startswith("runtime/"))
    cases = [
        (
            load_snapshot((DATA / "runtime" / f"{case_id}.json").read_bytes()),
            Annotation.model_validate_json((DATA / "evaluator" / f"{case_id}.json").read_bytes()),
        )
        for case_id in ids
    ]
    if json.loads(dataset_files(cases)["manifest.json"]) != manifest:
        raise ValueError("frozen dataset manifest mismatch")
    output = {
        "seed": SEED,
        "scenario_count": len(cases),
        "evidence_count": sum(len(snapshot.records) for snapshot, _ in cases),
        "splits": {},
    }
    for split in ("development", "held_out"):
        items = [(snapshot, label) for snapshot, label in cases if label.split == split]
        volumes = [len(snapshot.records) for snapshot, _ in items]
        output["splits"][split] = {
            "scenarios": len(items),
            "categories": Counter(label.category for _, label in items),
            "severity": Counter(label.severity for _, label in items),
            "complexity": Counter(label.complexity for _, label in items),
            "answerability": Counter(
                "insufficient" if label.abstain else "answerable" for _, label in items
            ),
            "evidence_types": Counter(
                row.evidence_type for snapshot, _ in items for row in snapshot.records
            ),
            "volume_histogram": Counter(str(volume) for volume in volumes),
            "volume_summary": {"min": min(volumes), "median": median(volumes), "max": max(volumes)},
            "recovery_actions": Counter(
                action.kind for _, label in items for action in label.expected_recovery
            ),
        }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT.parent / "dataset_summary.json").write_bytes(serialize(output))
    split_totals = {
        name.replace("_", " ").capitalize(): stats["scenarios"]
        for name, stats in output["splits"].items()
    }
    plot("splits.svg", "Scenario assignments", list(split_totals), [("Cases", split_totals)])
    charts = (
        ("categories", "Incident categories", "Synthetic scenario count"),
        ("severity", "Assigned severity", "Synthetic scenario count"),
        ("complexity", "Scenario complexity", "Synthetic scenario count"),
        ("answerability", "Answerability", "Synthetic scenario count"),
        ("evidence_types", "Evidence by record type", "Synthetic evidence count"),
        ("volume_histogram", "Evidence records per scenario", "Synthetic scenario count"),
        ("recovery_actions", "Expected recovery actions", "Synthetic action count"),
    )
    for key, title, xlabel in charts:
        series = [
            (name.replace("_", " ").capitalize(), stats[key])
            for name, stats in output["splits"].items()
        ]
        labels = {label for _, counts in series for label in counts}
        order = int if key == "volume_histogram" else str
        plot(f"{key}.svg", title, sorted(labels, key=order), series, xlabel)
    print(f"{output['scenario_count']} scenarios, {output['evidence_count']} evidence records")


if __name__ == "__main__":
    main()
