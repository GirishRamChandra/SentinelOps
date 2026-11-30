# Recovery safety and post-recovery verification

## Enforcement

The gateway trusts the application process, its SQLite file, the operator credential configuration and the fixture loader. The model, telemetry, tool arguments, proposals and displayed observations are untrusted data. An agent has read-only diagnostic and preview capabilities. Operator authentication and confirmation are outside model prompts and the tool registry. A person with privileged write access to the host database or trusted Python process is outside this threat model.

| Threat | Enforcement |
| --- | --- |
| Self-approval or direct execution | Dedicated human role, configured operator identity and credential check. Legacy fixture execution refuses all envelopes. |
| Cross-session or cross-scenario use | Exact run, session, scenario, plan and state binding comparison. |
| Replay or concurrent decisions | Single durable decision and transactionally serialized terminal commit. |
| Modified plan or stale state | Canonical fingerprints and revision are checked again before committing. |
| Invalid or unsupported actions | Typed allowlist, service scope, required arguments, plan bounds, provenance, prerequisites, ordering and preview are revalidated. |
| Embedded instructions | Content stays telemetry. Pydantic and the gateway reject unauthorized operations independently of the model. |
| Missing authorization | No durable synthetic write occurs before the approved state and its validated binding. |

## Execution and verification

Approved execution calculates an ordered transition against the session state and stores only that session's synthetic result. Every step checks its current prerequisites. If a previous action fails, subsequent actions with that explicit prerequisite, targeting the same service, or depending on its target service are skipped. Independent steps may continue. The frozen fixture is immutable and each session owns its isolated revision.

Rollback is an explicit catalog operation that requires an available prior release or configuration artifact and must appear in the approved plan. A failed action does not trigger an unapproved rollback. Partial outcomes preserve successful independent simulated changes and require a new investigation for further work.

The verifier collects timestamped before and after synthetic service-state observations with distinct evidence IDs. It checks intended field changes, residual health on the incident and target services, and retained account enablement or sessions for identity containment. Thus an applied action with remaining degradation yields partial recovery. An attempt with no change yields unsuccessful recovery. Complete recovery means the modeled state checks passed. The simulator does not replay an application workload or prove a real-world incident would be resolved. An isolation can remain an unresolved risk even when the isolation step itself applied.
