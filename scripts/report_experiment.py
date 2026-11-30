"""Write separate results and interpretation tables from frozen acquisition outputs."""

import json
from pathlib import Path

from sentinelops.evaluation.arms import ARMS

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results/task_07"
OUTPUT = RUN / "analysis"


def load(name):
    return json.loads((OUTPUT / name).read_bytes())


def ratio(value):
    n, d = value["n"], value["d"]
    return f"{n}/{d}" if d else "—"


def numeric(value):
    return "—" if value is None else f"{value:.2f}"


def table(stats):
    lines = [
        "| Arm | Complete / failed / incomplete | Exact cause / answerable | Answers / records "
        "| Class accuracy | Valid citations | Valid plans | Complete recoveries | Median / p95 s |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for arm, row in stats.items():
        lines.append(
            f"| {arm} | {row['completed']} / {row['failed']} / {row['incomplete']}"
            f" | {ratio(row['exact_cause'])} | {ratio(row['answer_coverage'])}"
            f" | {ratio(row['classification_accuracy'])} | {ratio(row['citations_validity'])}"
            f" | {ratio(row['valid_plans'])} | {ratio(row['recovery_complete'])}"
            f" | {numeric(row['latency_median'])} / {numeric(row['latency_p95'])} |"
        )
    return lines


def contrasts(pairs):
    lines = [
        "| Baseline | Paired n | Full minus baseline coverage | 95% bootstrap interval "
        "| Exact McNemar p | Median latency difference s |",
        "| --- | ---: | ---: | --- | ---: | ---: |",
    ]
    for arm in ARMS[:-1]:
        row = pairs[arm]["answered"]
        if not row:
            continue
        latency = pairs[arm]["latency"]
        lo, hi = row["percentile_95"]
        lines.append(
            f"| {arm} | {row['pairs']} | {row['difference']:+.3f} | "
            f"[{lo:+.3f}, {hi:+.3f}] | {row['mcnemar_exact_p']:.4f} | "
            f"{numeric(latency['median_difference_seconds'] if latency else None)} |"
        )
    return lines


def failures():
    tagged = load("held_out_failures.json")
    encountered = set()
    lines = []
    for item in tagged:
        scenario, arm = item["scenario_id"], item["arm"]
        novel = [tag for tag in item["tags"] if tag not in encountered]
        if not novel:
            continue
        encountered.update(novel)
        directory = RUN / "held_out" / scenario / str(ARMS.index(arm) + 1)
        record = json.loads((directory / "result.json").read_bytes())
        report = record.get("report", {})
        candidates = report.get("candidates", [])
        evidence = report.get("evidence", [])
        excerpt = ". ".join(row["observation"][:130] for row in evidence[:2])
        candidate = candidates[0]["cause"] if candidates else "none"
        path = directory.relative_to(ROOT)
        lines.append(
            f"- **{', '.join(novel)}** in {arm}, scenario `{scenario}`. "
            f"Termination `{record['reason']}`. Leading candidate `{candidate}`. "
            f"Sample stored observations: {excerpt or 'none'}. "
            f"[Prediction](../{path}/result.json)"
        )
    return lines


def main():
    development = load("development_metrics.json")
    held = load("held_out_metrics.json")
    pairs = load("held_out_paired.json")
    paired_exact = [pairs[arm]["exact_cause"] for arm in ARMS[:-1]]
    lines = [
        "# Task 07 observed experimental results",
        "",
        "## Development",
        "",
        *table(development),
        "",
        "## Held-out",
        "",
        *table(held),
        "",
        "Exact cause is normalized annotation-text match, a strict proxy. Citation validity "
        "measures ID provenance. Independent semantic grading and service-level cause "
        "adjudication remain pending.",
        "",
        "## Paired held-out coverage and ablation",
        "",
        *contrasts(pairs),
        "",
        "Coverage differences indicate how often the systems answered. Full versus "
        "Multi-agent without verification is the direct verifier contrast. The shared "
        "recovery controls cannot be isolated by the planned arms.",
        "",
        "The paired exact-text endpoint, relative effects where defined, and latency "
        "intervals are in the statistical artifacts.",
        "",
        f"The exact-text contrasts use {paired_exact[0]['pairs'] if paired_exact[0] else 0} "
        "answerable scenario pairs per baseline.",
        "",
        "## Representative failure cases",
        "",
        *failures(),
        "",
        "## Artifacts",
        "",
        "- [Development metrics](../results/task_07/analysis/development_metrics.json)",
        "- [Held-out metrics](../results/task_07/analysis/held_out_metrics.json)",
        "- [Paired statistics](../results/task_07/analysis/held_out_paired.json)",
        "- [Stratified metrics](../results/task_07/analysis/held_out_categories.json)",
        "- [Held-out failure tags](../results/task_07/analysis/held_out_failures.json)",
        "- [Held-out coverage figure](../results/task_07/analysis/held_out/accuracy_coverage.svg)",
        "- [Paired ablation figure](../results/task_07/analysis/held_out/paired_ablation.svg)",
        "- [Configuration freeze](../results/task_07/freeze.json)",
        "- [Artifact checksums](../results/task_07/artifact_manifest.json)",
        "",
    ]
    (ROOT / "reports/task_07_observed_results.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
