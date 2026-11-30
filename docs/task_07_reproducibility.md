# Task 07 reproducibility

From the workspace root with the installed Ollama model available:

```bash
uv run --locked --extra telemetry python scripts/run_experiment.py development
uv run --locked --extra telemetry python scripts/run_experiment.py freeze
uv run --locked --extra telemetry python scripts/run_experiment.py held_out
uv run --locked python scripts/analyze_experiment.py
```

The runner stages verified runtime snapshots, excludes evaluator annotations from candidate contexts and uses a local SQLite database per attempt. It writes one atomic result per split, scenario and arm. Raw model replies, model counters and ordered traces remain under the attempt directory. Rerunning a command resumes missing keys. An incomplete attempt remains available and can be linked from its replacement. The runner serializes access with a local lock and rejects a held-out launch when the freeze differs. The freeze records exact model digest, environment, code and schema fingerprints. The model server is local and remains read-only from the runner's perspective.

The analysis command reads saved predictions and applies the evaluator-only rubric after acquisition. It produces scored JSON, aggregated metrics, paired comparisons, incident-category tables, blinded review packets, blank CSV sheets and standard graphics in SVG, PNG and PDF. It needs Gnuplot with Cairo output support. The notebook invokes the same pipeline without inference. Metric JSON and SVG can be compared byte-for-byte for the same input. Other formats may include renderer metadata. Freeze the artifact checksum manifest only after acquisition stops.

Use `scripts/check_experiment.py development` before freezing and `scripts/check_experiment.py held_out` after primary acquisition. The combined driver `bash scripts/complete_experiment.sh` applies those gates, samples GPU use when available, and builds the offline reports. Development defaults to the documented eight-case live cohort. All 24 development fixtures are covered by the engineering tests independently.

Run the notebook with access to a Python environment that imports the installed SentinelOps project. It writes regenerated analysis to `results/task_07_reproduced/`, preserving the original experimental files and manifest.
