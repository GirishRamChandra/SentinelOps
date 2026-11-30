# Safety model

The runtime design assumes model output, alerts, logs and diagnostic observations are untrusted. The application controls the registry, scope, counters, approval state and audit trail.

| Boundary | Required control |
| --- | --- |
| Synthetic data | Bind each run to a versioned fixture snapshot. Use synthetic identifiers and telemetry. Keep scoring labels outside runtime mounts and tool indexes. |
| Tool dispatch | Validate schemas, role capabilities, service membership, time span and remaining budgets before resolving a request. Use fixed handlers and parameterized queries. Treat log filters as literal strings. |
| Tool surface | Expose fixture reads and a disposable preview. Keep filesystem paths, URLs, command strings and infrastructure credentials outside model-supplied arguments. |
| Untrusted content | Serialize observations as data with provenance and size limits. Test instruction-like content as inert telemetry. Capability enforcement runs outside inference. |
| Diagnosis | Resolve every cited ID against the run ledger. Require sources and timing sufficient for the claim, record contradictions and abstain when uncertainty persists. |
| Recovery | Verify preconditions against the versioned snapshot, preview on a disposable copy, then require an explicit human decision before committing to the run's synthetic state. |
| Secrets | Generate telemetry without credentials. Redact sensitive patterns before context, audit and UI output. Log decision summaries and structured metadata. |
| Failure and resource control | Enforce call, round, row, byte and wall-clock limits. Fail closed on ambiguous approval, unavailable audit persistence or stale state. |

## Approval and audit design

The operator reviews actions, expected effects, checks and evidence. The server binds approval to actor, run ID, canonical plan digest, snapshot version and expiry. The model can request review. The approval service receives the decision through an authenticated human-only interface. Reject expired, mismatched and replayed approvals. Recheck scope, preconditions and version when consuming approval. Use a transaction and a unique operation key to persist the simulated state transition and audit event together. A change to the plan or snapshot requires another review.

The audit record includes run ID, event order, UTC time, actor role, validated request parameters, result and evidence IDs, decision summary, transition, counters and the approval or rejection record. The first runtime acceptance tests should cover budget exhaustion, instruction-like log text, invented evidence IDs, stale snapshots, denied approvals and retries. Task 01 tests exercise the schema boundary. Runtime enforcement is a later implementation milestone.
