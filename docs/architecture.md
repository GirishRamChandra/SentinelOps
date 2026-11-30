# Architecture specification

The runnable Task 04 investigation path is documented in the [multi-agent workflow](multi_agent_workflow.md).

```mermaid
flowchart LR
    Alert[Synthetic alert] --> Graph[LangGraph orchestration]
    Graph --> Investigator[Investigation Agent]
    Graph --> Verifier[Verification Agent]
    Graph --> Planner[Recovery Planning Agent]
    Model[Local inference adapter] --- Investigator
    Model --- Verifier
    Model --- Planner
    Investigator --> Gateway[Typed capability gateway]
    Verifier --> Gateway
    Gateway --> Snapshot[(Synthetic telemetry)]
    Planner --> Preview[Disposable recovery preview]
    Preview --> Graph
    Analyst[Human reviewer] --> Gate[Approval service]
    Graph <--> Gate
    Gate --> Apply[Approved simulated execution]
    Graph --> Audit[(SQLite checkpoints and audit)]
    Audit --> Dashboard[Read-only dashboard]
```

## Agent responsibilities

| Agent | Receives | Returns and decision authority |
| --- | --- | --- |
| Investigation | Alert, evidence, remaining budgets, optional follow-up | Selects a typed diagnostic or proposes a hypothesis with evidence IDs, incident class and severity. Can abstain. |
| Verification | Alert, hypothesis, shared evidence, remaining budgets | Uses a fresh model context to seek counterevidence and assess IDs, time order and alternatives. Returns accept, targeted follow-up or abstain with cited support and contradictions. |
| Recovery Planning | Verified diagnosis, evidence and current synthetic snapshot reference | Proposes allowlisted corrective actions, acceptance metrics and fallback. The preview service checks preconditions and effects on a disposable copy. |

Use a LangGraph `StateGraph` with application-owned conditional edges. The Pydantic contracts in `orchestration/state.py` define the initial state, evidence and structured decisions. Keep trusted run context, such as budgets, snapshot scope and human identity, outside model control. Graph nodes validate model outputs before updating trusted state. A new diagnostic decision depends on returned evidence, including empty and contradictory results. Verification can order a specific follow-up or return control to investigation with a question. The independent context receives the proposed claim and observable evidence with no investigator reasoning trace.

```mermaid
stateDiagram-v2
    [*] --> Investigating
    Investigating --> Investigating: validated diagnostic and budget remains
    Investigating --> Verifying: cited hypothesis
    Verifying --> Verifying: authorized independent lookup
    Verifying --> Investigating: evidence gap and budget remains
    Investigating --> Abstained: evidence insufficient or budget exhausted
    Verifying --> Abstained: unsupported claim and no viable follow-up
    Verifying --> Planning: supported claim and contradictions resolved
    Planning --> Diagnosed: no valid recovery preview
    Planning --> AwaitingApproval: preconditions and preview pass
    AwaitingApproval --> Rejected: deny or expire
    AwaitingApproval --> Simulated: authorized approval and recheck passes
    AwaitingApproval --> Diagnosed: snapshot stale or recheck fails
    Simulated --> [*]
    Rejected --> [*]
    Diagnosed --> [*]
    Abstained --> [*]
    Failed --> [*]
```

Any active state can terminate as failed on unrecoverable system errors. Candidate development defaults are six investigation rounds, twelve diagnostic attempts shared by both diagnostic roles, one recovery preview and a two-minute autonomous deadline. Count failures and denied calls toward the applicable budget. Add a graph recursion ceiling and timeout per call. Human wait time has a separate expiry. Use LangGraph checkpointing and an interrupt to suspend review, with the approval service validating the resume before any simulated execution. [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

## Diagnostic interfaces

All read requests use a synthetic service ID, a timezone-aware half-open time window and a bounded row count. The application injects the run-scoped data source. Each result carries stable evidence IDs, service, source, timestamp and a bounded observation.

| Request | Expected operation |
| --- | --- |
| Log search | Literal text filter over synthetic service log records |
| Metric analysis | Summarize an allowlisted metric against its synthetic baseline and identify time buckets contributing to the change |
| Deployment history | Return version, status and rollout timing for service changes |
| Dependency inspection | Return dependency edges applicable to the requested window |
| Security event correlation | Group synthetic authentication, authorization or policy events by opaque subject and time |
| Recovery preview | Validate action preconditions, forecast synthetic postconditions on a disposable copy and return check outcomes for the snapshot |

SQLite stores checkpoints and append-only audit events with per-run ordering and stable evidence provenance. The dashboard reads exported or read-only run data. The inference adapter accepts structured requests with a provider-independent output schema. Endpoints are set by trusted configuration.
