# Diagnostic tool API

Construct `ToolGateway(snapshot, audit)` in the trusted application. The snapshot comes from validated runtime fixture bytes. Pass a trusted role and agent identifier to `invoke(role, agent_id, name, payload)`. Alternatively, bind that identity once with `langchain_tools(role, agent_id)`. The returned LangChain tools advertise Pydantic input schemas and dispatch through the same gateway. Their content is a JSON-compatible `ToolResponse`. Route unknown tool requests through the gateway if they must appear in the audit trail.

## Requests and responses

Read requests use a synthetic service, an aware half-open interval `[start, end)` of up to one day, a `limit` of 1–50 and an optional `offset`. Use the returned `page.next_offset` to continue the same query. Optional `scenario_id` asserts the active fixture ID. An alternate ID is denied. Trusted application code binds the session before any model call.

| Tool | Additional inputs | Returned observations |
| --- | --- | --- |
| `log_search` | `keyword`, `severity`, `event_type` | Matching structured application, authentication and security-alert records. The keyword is case-insensitive literal text. Severity filters use explicit level codes when present. Frozen records have unknown log severity. |
| `metric_analysis` | `metric` | Samples with deviation and anomaly flags, query statistics, baseline statistics and page-local anomalous windows. Metrics include CPU, memory, latency, error rate, queue depth and request volume when recorded. The frozen dataset has no request-volume series. |
| `deployment_history` | Optional `symptom_at`, default the scenario alert timestamp | Deployment and configuration records on the requested service and signed seconds from each change to the symptom. |
| `dependency_inspection` | Common read fields | Direct upstream and downstream edges, explicit snapshot health and transitive potentially affected services. Propagation is an inference over topology. |
| `security_event_correlation` | Optional `event_type` and fictional `subject`, `bucket_minutes` from 1–60 | Security, authentication, network and cross-check records grouped by service, subject and UTC bucket on the returned page. Signal and cross-check roles use visible record codes and do not settle a hypothesis. |
| `recovery_simulation` | One to five predefined `actions` with synthetic service targets | Per-action outcome, precondition detail, expected state field and value, potential side effect and overall preview status. |

Metric baselines use up to the 50 most recent same-service, same-metric samples in the day preceding the query window. With two or more baseline samples, the anomaly threshold is the maximum of three sample standard deviations, 20% of the absolute baseline mean and one unit. Query statistics describe the whole filtered window. Flagged window intervals span consecutive returned samples. A single flagged sample has identical first and last timestamps. The baseline is a local reference for synthetic telemetry; anomaly and deployment timing support investigation rather than causal attribution.

The response contains tool name, invocation ID, scenario ID, latency in milliseconds, execution status, evidence IDs, typed observations and observation count. It may include pagination, warnings, error text or typed summaries. Status is `success`, `empty`, `invalid_arguments`, `permission_denied` or `internal_error`. Recovery reports the modeled outcome independently as `applied`, `partial`, `failed` or `rejected`. A successful call can return a rejected preview. Preview applies calculations to a disposable in-memory copy.

## Development demonstration

From the repository root:

```bash
uv run --locked python scripts/demo_diagnostics.py
```

The demo selects only development fixtures. It writes JSON and a local SQLite audit under `results/`. The instruction-like log example uses an in-memory overlay on a development fixture. Evidence and query results are reproducible. Invocation IDs, timestamps in SQLite and elapsed durations vary. [Representative output](../reports/diagnostic_demo_outputs.json)
