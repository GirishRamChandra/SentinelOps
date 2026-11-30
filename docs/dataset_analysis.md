# Synthetic dataset analysis

The frozen corpus contains 36 incidents and 1,596 evidence records. The development split has 24 cases and a median of 45 records per case. The held-out split has 12 cases and a median of 44 records per case. Six cases are marked insufficient. The corpus has eight expected recovery action types. Availability (8), unknown (6) and configuration (5) are the most frequent categories.

The held-out split has proportionally more multi-stage cases (6 of 12 versus 6 of 24), so aggregate comparisons should be interpreted alongside per-complexity outcomes. The held-out set has no benign-labeled case. The charts describe this synthetic corpus.

| Figure | Figure |
| --- | --- |
| [Incident categories](figures/categories.svg) | [Split sizes](figures/splits.svg) |
| [Severity](figures/severity.svg) | [Scenario complexity](figures/complexity.svg) |
| [Answerability](figures/answerability.svg) | [Evidence type](figures/evidence_types.svg) |
| [Evidence volume](figures/volume_histogram.svg) | [Recovery action coverage](figures/recovery_actions.svg) |

[Machine-readable distributions](dataset_summary.json) contain counts by split. Once the corpus verifies, regenerate the SVGs and summary with `uv run --locked python scripts/analyze_dataset.py` from the repository root with Gnuplot installed.
