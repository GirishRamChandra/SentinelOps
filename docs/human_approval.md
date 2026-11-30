# Human approval and simulated execution

The trusted host calls `RecoveryApproval.investigate(workflow, snapshot)` to run the investigation and open a review when a verified, valid, previewed plan exists. It can also hand off a completed trusted run through `prepare`. Preparation recomputes evidence validation and the simulator preview. The LangGraph review node interrupts with the verified diagnosis, cited evidence, exact actions and ordering, proposed effects, risks, predicted simulator outcome and approval expiry.

The binding includes the investigator run ID, recovery session ID, scenario ID, state revision, canonical plan SHA-256 fingerprint and a fingerprint of the isolated starting state. The operator sees the full request before deciding. Approval uses a configured local operator identity and a separate operator credential. The trusted operator interface passes an explicit decision and the exact binding. Role names supplied by an agent carry no authority.

```mermaid
stateDiagram-v2
    [*] --> Pending: valid plan and review interrupt
    Pending --> Rejected: operator rejects
    Pending --> Cancelled: operator cancels
    Pending --> Expired: deadline
    Pending --> Approved: authenticated explicit approval
    Approved --> Expired: deadline before commit
    Approved --> Executed: synthetic incident checks pass
    Approved --> PartialRecovery: changed state and unresolved symptoms
    Approved --> ExecutionFailed: failed or blocked execution
    Executed --> [*]
    PartialRecovery --> [*]
    ExecutionFailed --> [*]
    Rejected --> [*]
    Cancelled --> [*]
    Expired --> [*]
```

```mermaid
sequenceDiagram
    participant I as Investigation graph
    participant G as Safety gateway
    participant L as Approval graph
    participant H as Local operator
    participant D as SQLite
    participant S as Synthetic simulator
    I->>G: Verified evidence, validated plan and preview
    G->>S: Independently recompute read-only preview
    G->>D: Store bound pending request
    G->>L: Start approval thread
    L-->>H: Interrupt with diagnosis, evidence, plan, risks and expiry
    H->>G: Authenticate and submit exact decision
    G->>L: Resume with Command
    L->>D: Compare and persist decision
    opt Approved and current binding
        L->>S: Revalidate and calculate ordered transitions
        S-->>L: Action outcomes and diagnostic state
        L->>D: Commit isolated state, verification and audit atomically
    end
    G-->>H: Terminal disposition and evidence
```

## Restart and concurrency

SQLite is the durable source of truth. Graph checkpoints are in memory. On resume the service loads the stored request, re-creates the side-effect-free interrupt under the same session thread ID, and resumes it with `Command`. Approval and execution persist in separate transactions so a process that stops after approval can be restarted with `continue_approved` by the same authenticated operator. SQLite `BEGIN IMMEDIATE` serializes competing decisions and commits. A completed session consumes the decision even if it changed no service state. Expiry is checked when a session is observed, resumed or committed. A terminal disposition requires a new investigation to reconsider recovery.

## Local terminal

Configure `SENTINELOPS_OPERATOR_SECRET` in the trusted host environment with a strong secret of at least 24 characters. The configured operator identifier defaults to `reviewer` and can be set with `SENTINELOPS_OPERATOR_ID`. Keep the credential outside model context and command-line arguments. The terminal prompts for it without echoing it. Supply a fresh request path for each preparation.

```bash
uv run --locked python scripts/recovery_review.py prepare --trace reports/task_05_development_traces.json
uv run --locked python scripts/recovery_review.py decide
```

The terminal displays the canonical review from SQLite and asks the operator to enter the printed fingerprint suffix to approve, or explicitly reject or cancel. Use `status` to inspect a session and `continue` after interruption with a persisted approval. The provided terminal demonstration accepts development fixtures.
