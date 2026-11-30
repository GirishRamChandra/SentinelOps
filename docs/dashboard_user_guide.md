# SentinelOps dashboard user guide

## Local launch

From the workspace root, install the existing locked dashboard and optional telemetry packages.

```bash
uv sync --locked --extra dashboard --extra telemetry
uv run --locked --extra dashboard --extra telemetry streamlit run src/sentinelops/dashboard/app.py
```

Open the loopback URL printed by Streamlit. The project configuration binds to `127.0.0.1`. Start the existing local Ollama service with `qwen2.5-coder:7b` available for the live mode. Recorded mode is the default and needs only the saved artifacts.

For live recovery reviews, set `SENTINELOPS_OPERATOR_SECRET` in the trusted shell before starting Streamlit. Enter a strong generated value of at least 24 characters using a silent prompt. Use that same value when entering the dashboard's operator form. The configured principal defaults to `reviewer` and can be set through `SENTINELOPS_OPERATOR_ID`.

```bash
read -rs SENTINELOPS_OPERATOR_SECRET
export SENTINELOPS_OPERATOR_SECRET
uv run --locked --extra dashboard --extra telemetry streamlit run src/sentinelops/dashboard/app.py
```

## Pages

| Page | Main controls |
| --- | --- |
| Command Center | Select a topology focus or telemetry service, then select latency or errors. |
| Incident Investigation | Choose a development case, start live inference or review the captured trace, then export. |
| Agent Observatory | Follow the chronological workflow, model timings, token usage and diagnostic calls. |
| Evidence Explorer | Filter by service, evidence type, observed time, search or citation membership. |
| Recovery Control Center | Review validated actions and preview, authenticate to approve or reject, and inspect verified outcomes. |
| Experimental Analytics | Select a frozen split, arms and metric. Inspect paired intervals and categorized failures. |
| Safety and Audit Logs | Filter the selected run's safe audit streams and export JSON or CSV. |
| System Information | Check local model reachability and verify frozen file hashes without rerunning the benchmark. |

Evidence and audit timestamps are labeled UTC for direct comparison with the source records. JSON exports retain structured records. Markdown summaries capture the investigation or plan context. CSV audit exports protect cells that start with spreadsheet formula characters.

## Modes

**Recorded Demonstration** displays captured Task 05 investigations and the associated Task 06 recovery record when the run IDs match. It performs no model inference. Recorded controls cannot authorize another recovery.

**Live Investigation** runs the existing LangGraph workflow and local model on one of three approved development fixtures. Progress is derived from actual SQLite events. If Ollama is offline or the installed model is absent, switch to Recorded Demonstration to inspect existing results.
