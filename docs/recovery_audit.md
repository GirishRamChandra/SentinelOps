# Local recovery observability

The run ID is the correlation key from investigation through recovery and is reused as the local trace ID. The session ID and scenario ID are recorded on the recovery side. Every table remains in a local SQLite database.

| Table | Purpose |
| --- | --- |
| `investigation_events` | Ordered agent transitions, candidate and verification decisions, validation, model latency, available token counts and termination reasons |
| `tool_invocations` | Typed call IDs, sanitized parameters, evidence IDs, latency, role decision and status |
| `recovery_sessions` | Immutable review artifact, trusted snapshot, evolving synthetic state and revision, approval state and committed execution result |
| `recovery_events` | Ordered requests, human decisions, expiry, violations, execution outcomes, duration, evidence references and post-recovery verification |

Join investigation and recovery by `run_id`. Join diagnostic calls using their recorded invocation IDs. Join recovery events by `session_id` and read each stream in `sequence` order. The final event stores the verification disposition, unresolved risks and newly collected state evidence IDs. Authorization errors use fixed categories. Credentials and raw environment variables are absent from these records. The approval transaction excludes credential fields from serialization and sends only the authenticated operator identifier to LangGraph.

Install the optional OpenTelemetry SDK with `uv sync --locked --extra telemetry`. The service generates local preparation and resume spans. Their IDs are recorded on relevant audit events under the run trace ID. It uses an empty resource and no network exporter, collector or global provider. SQLite events continue to work without the SDK.

For formal evaluation, distinguish autonomous investigation time, operator wait, simulator time and post-recovery verification time. The five experimental arms and evaluation protocol remain unchanged.
