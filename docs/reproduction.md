# Reproduction guide

## Local dashboard and engineering checks

Use Python 3.12 and `uv sync --locked --extra dashboard --extra telemetry`. Start `streamlit run src/sentinelops/dashboard/app.py` through the locked environment. The default view reads the archived development traces and the frozen Task 07 aggregate artifacts. The separate public bundle can be staged using the deployment guide.

```bash
uv run --locked --extra dashboard --extra telemetry pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv lock --check
uv pip check
```

## Frozen analysis

The publication checkout includes the 74 frozen dataset files and the analysis inputs needed by the dashboard. The complete local Task 07 archive is kept separately at `results/task_07`. Keep its original directory layout and manifest when restoring it. This archive has 820 hashed artifacts, including raw predictions, case-level records and rendered analysis. With the archive present, the System Information page verifies all 820 hashes and the 74 dataset hashes. The portable profile verifies only its 13 declared assets.

The [Task 07 notebook](../notebooks/task_07_evaluation.ipynb) reads existing predictions and regenerates analysis without inference. Follow the [original reproduction instructions](task_07_reproducibility.md) for archive structure and commands. Use a separate output directory for regenerated analysis. This audit preserved the existing results and performed no benchmark rerun.
