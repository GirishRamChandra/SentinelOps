#!/usr/bin/env bash
# Run from the workspace root. Wait for the active development acquisition if it exists.
set -euo pipefail
runtime_python="${SENTINELOPS_EXPERIMENT_PYTHON:-.venv/bin/python}"
task_output=results/task_07
mkdir -p "$task_output"
while ! flock -n "$task_output/runner.lock" true; do
    sleep 10
done
"$runtime_python" scripts/run_experiment.py development
"$runtime_python" scripts/check_experiment.py development | tee "$task_output/development_audit.json"
"$runtime_python" scripts/analyze_experiment.py --no-figures
"$runtime_python" scripts/run_experiment.py freeze
sampler_pid=
if command -v nvidia-smi >/dev/null; then
    nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv -l 5         > "$task_output/held_out_gpu_samples.csv" 2> "$task_output/held_out_gpu_stderr.log" &
    sampler_pid=$!
fi
stop_sampler() {
    if [[ -n "$sampler_pid" ]]; then
        kill "$sampler_pid" 2>/dev/null || true
        wait "$sampler_pid" 2>/dev/null || true
    fi
}
trap stop_sampler EXIT
"$runtime_python" scripts/run_experiment.py held_out
stop_sampler
sampler_pid=
"$runtime_python" scripts/check_experiment.py held_out | tee "$task_output/held_out_audit.json"
"$runtime_python" scripts/analyze_experiment.py
"$runtime_python" scripts/report_experiment.py
