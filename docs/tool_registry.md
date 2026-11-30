# Tool registry and permissions

```mermaid
flowchart LR
    A[Agent with trusted role binding] --> R[Typed LangChain adapters]
    R --> G[Tool gateway]
    G --> C[Registry and permission checks]
    C --> D[Scenario-bound diagnostics]
    C --> P[Non-mutating recovery preview]
    D --> S[(Active synthetic snapshot)]
    P --> S
    D --> V[Validate evidence and response]
    P --> V
    C --> L[(SQLite audit)]
    V --> L
    L --> A
```

The registry defines names, descriptions, input and output schemas, role policy, read-only capabilities and per-call result limits. The gateway binds a snapshot and caps attempted invocations. The session defaults to 32 attempts across all roles and can be configured from 1 to 100 by trusted code. Denied and invalid calls consume attempts. Each query returns at most 50 primary observations. Recovery accepts at most five actions and previews only. Metric baselines and dependency summaries can cite additional records.

| Capability | Investigation | Verification | Recovery planning |
| --- | --- | --- | --- |
| Log search | Yes | Yes | — |
| Metric analysis | Yes | Yes | — |
| Deployment history | Yes | Yes | — |
| Dependency inspection | Yes | Yes | Yes |
| Security event correlation | Yes | Yes | — |
| Recovery preview | — | — | Yes |

Role and agent identifiers come from the application. Unknown capabilities, forbidden roles, depleted budgets and cross-scenario requests are denied before dispatch. Closed input schemas reject command, path and URL fields. Literal search text stays data. Agents receive only the adapters selected for the bound role. Trusted host code retains the simulator's state-changing method.
