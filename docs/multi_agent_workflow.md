# Multi-agent investigation workflow

Task 04 implements the full diagnostic path for synthetic incidents. Trusted application code supplies one validated runtime snapshot. The graph shares its evidence ledger, candidate hypotheses and verification decisions across three separate model invocations. Each role receives its own system prompt and JSON context. All tool calls pass through the Task 03 gateway.

```mermaid
stateDiagram-v2
    [*] --> Initialize
    Initialize --> Investigate
    Investigate --> DiagnoseWithTool: model selects a permitted read
    DiagnoseWithTool --> Investigate: new or empty observations
    Investigate --> Verify: grounded candidate hypotheses
    Verify --> DiagnoseWithTool: follow-up read
    Verify --> Investigate: candidate contradicted
    Verify --> Recover: candidate supported
    Recover --> Preview: grounded proposed actions
    Recover --> Finalize: abstain from changes
    Preview --> Finalize: record hypothetical outcome
    Investigate --> Finalize: abstention, invalid evidence, failure or limit
    Verify --> Finalize: insufficient evidence, invalid citations, failure or limit
    DiagnoseWithTool --> Finalize: integrity failure or budget stop
    Finalize --> [*]
```

```mermaid
sequenceDiagram
    participant G as LangGraph controller
    participant I as Investigation Agent
    participant T as Scenario-bound gateway
    participant V as Verification Agent
    participant R as Recovery Planning Agent
    participant A as SQLite audit
    G->>I: Incident, evidence, recent tool outcomes
    loop Model-selected diagnostics within budget
        I-->>G: Validated tool selection
        G->>T: Authorized typed read
        T->>A: Invocation with sanitized arguments
        T-->>G: Observations and evidence IDs
        G->>I: Updated evidence ledger
    end
    I-->>G: Evidence-backed candidates or abstention
    G->>V: Candidates and evidence in a fresh context
    V-->>G: Support, contradiction, follow-up or insufficient evidence
    opt Verified hypothesis
        G->>R: Verified findings and action catalog
        R-->>G: Evidence-backed actions or no change
        G->>T: Non-mutating preview if justified
        T-->>G: Hypothetical per-action outcomes
    end
    G->>A: Structured decisions, model usage and termination
```

| Role | Responsibility | Permitted gateway operations |
| --- | --- | --- |
| Investigation | Choose subsequent reads, propose up to three candidate causes, cite supporting and contrary evidence, or abstain | Logs, metrics, deployment history, dependencies, security correlation |
| Verification | Review evidence and alternatives in a new invocation, request specific follow-up, reject a hypothesis or endorse a supported candidate | Same five read tools |
| Recovery planning | Propose justified allowlisted actions and cite verified evidence. Record prerequisites and side effects. | Disposable recovery preview. The registry also permits dependency inspection. The Task 04 recovery node invokes only preview. |

Independent review means a separate prompt and invocation with its own context. The underlying model can be shared and its errors can be correlated. Tool argument validation, capability checks, evidence membership and plan preview status are enforced by code. Semantic support and causal interpretation remain model judgments. A candidate may have contrary evidence, which remains visible in the verification context and final report.

## Deciding when to stop

Defaults preserve the Task 01 six investigation rounds, twelve tool attempts and two-minute investigation budget. Task 04 asks for a model-selected corroborating read before the first evidence-backed candidate when fewer than two diagnostic attempts have been made. The threshold is configurable. The corroboration schema excludes the previous diagnostic type, and the model selects the remaining tool, scope and arguments. Task 04 also adds three verification cycles, twelve model attempts, forty seconds per model attempt, one retry and one dispatch per identical normalized request. Tool and model budgets apply across roles. Loops have explicit terminal reasons and a LangGraph recursion ceiling. A confirmed diagnosis can survive a recovery-planning failure or a rejected preview, which appears as a separate termination reason rather than a successful recovery.

The graph includes no recovery execution route. It yields a candidate and its hypothetical preview for later human review. Checkpoint persistence, approval enforcement and dashboard integration are later milestones. The [evaluation protocol](evaluation_protocol.md) still defines the five comparison arms and data split. This workflow implements the full investigation path for later controlled comparisons.
