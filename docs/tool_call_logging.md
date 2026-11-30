# Tool-call logging

The gateway writes one append-only application record per invocation to a local SQLite `tool_invocations` table. The ordered row includes an invocation ID, trusted agent identifier, tool, scenario and status. Its typed payload also stores UTC start time, duration in milliseconds, sanitized parameters, returned evidence IDs and the permission decision.

Approved enum fields, bounded numeric parameters, serialized timestamps and allowlisted preview action identifiers can be logged. Free-text keywords and subject values are recorded as lengths only. Invalid raw parameters and unknown tool names are withheld. The audit holds observable activity, with no model reasoning or raw telemetry. SQLite persistence must succeed before the gateway returns a diagnostic result. Trusted callers handle SQLite I/O errors and control database access. Keep external tracing disabled or use trusted local callbacks if wrapping LangChain tooling.

Query the stored payloads in `sequence` order for a stable capture of the actual insertion order. Future graph-level audit events can correlate tool invocations by scenario and invocation ID. The demo creates the audit database using `--audit-db` or writes it to `results/diagnostic_demo.sqlite3`.
