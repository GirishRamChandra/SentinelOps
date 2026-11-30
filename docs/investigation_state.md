# Investigation state and traces

The LangGraph state envelope holds a Pydantic `RunState`. It contains the run and scenario identities, alert and description, current stage, deduplicated fixture evidence, current candidates and their contrary citations, review history, verified candidate, recovery proposal and preview, tool responses, model attempts, counters, warnings, final status and termination reason. Each run creates its own fixture gateway, graph, request-signature counts and deadline. The application records candidate changes and prior decisions in an ordered timeline.

Task 01's foundational contracts remain available. Task 04 reuses its `Alert` and hypothesis classification fields. It adds `Candidate`, `IndependentReview`, `RecoveryDecision` and `RunState` so the runnable graph supports multiple hypotheses, four verification outcomes and the Task 03 preview response. A terminal `diagnosed` disposition means a candidate passed review. `abstained` means the run finished without a verified candidate, and `failed` identifies an operational failure before diagnosis or a runtime integrity failure. Review approval in Task 04 concerns diagnostic evidence. Human approval to execute a recovery action is outside this graph.

`investigation_events` in SQLite captures ordered transitions, structured decisions, model invocation IDs, latency, available tokens, sanitized tool arguments, evidence references, preview outcomes and final reasons. The existing `tool_invocations` table records the permission decision and can be joined by invocation ID. `InvestigationAudit.timeline(run_id)` returns ordered, JSON-compatible event dictionaries. Runtime traces contain observable events only. No agent module imports evaluation annotations or loads a dataset path.

## Development demonstration

From the project root, with the existing Ollama model available:

```bash
uv run --locked python scripts/demo_investigations.py
```

The script checks development membership and runs one straightforward, one multi-stage and one insufficient-evidence fixture. It writes actual reports and their SQLite-derived event timelines under `results/`. Use `--output` and `--audit-db` to select local artifact paths. The records are qualitative demonstrations. The script runs a schema-guided tool-selection smoke test and no held-out cases. [Recorded development traces](../reports/investigation_demo_traces.json)

Use `--recovery-probe` for a separate standalone planner smoke test. This mode supplies a curator-verified finding based on development fixture observations, then validates the model's citations and previews its selected action. It does not contribute to the autonomous run outcomes. [Recorded standalone recovery probe](../reports/investigation_recovery_probe.json)
