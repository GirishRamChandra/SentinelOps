# Recovery plan, validation and preview

A candidate plan carries the verified cause, reviewed supporting IDs, affected synthetic services, ordered proposed actions and their prerequisites and possible side effects. The planner can suggest a rollback where supported. Each action may reference earlier actions using one-based positions. Deterministic catalog rules supply expected field changes and corresponding verification checks. Original service state and hypothetical post-preview state appear separately in the report.

```mermaid
flowchart LR
    D[Verified finding] --> P[Model proposes ordered plan]
    P --> C{Deterministic preflight}
    C -->|Invalid| F[Return validation issues]
    C -->|Insufficient support| F
    C -->|Valid| S[Copy synthetic service state]
    S --> X[Preview actions in order]
    X --> R[Report predicted state and unresolved issues]
```

## Preflight

| Check | Enforcement |
| --- | --- |
| Scope and shape | Typed synthetic service, existing action catalog and one to five actions for a nonempty plan |
| Evidence | IDs must be verified, collected, unchanged from the fixture and include evidence from the target service |
| Compatibility | Containment and policy changes require a security diagnosis. Benign and unknown diagnoses do not justify mutation. |
| Ordering | Declared dependencies refer to distinct earlier steps. Account suspension precedes revocation when both appear. |
| Conflicts and excess | Duplicate and already-satisfied actions are rejected. Critical services cannot be isolated, and isolation cannot be combined with another operation on the same service. |
| Preconditions | Configuration or release restoration requires a prior artifact. Identity operations target only auth. |

The result distinguishes `valid`, `invalid` and `insufficient_support`. An unverified citation is rejected before it can enter the stored plan. The action's text justification is descriptive, and the rule catalog determines predicted state updates. Validation cannot prove that a matching action will resolve the incident's deeper cause. A no-action decision can follow a verified diagnosis.

## Preview

The read-only gateway passes validated action order and dependency positions to the existing simulator. The simulator applies predicted changes only to a disposable copy. It rejects a dependent action when an earlier required step failed or was rejected. An unrelated action can still apply, producing a partial outcome. The simulator can report restart failure, a hypothetical effect or an unresolved issue without modifying the active snapshot. The workflow exposes per-action outcomes, predicted state, unresolved issues and catalog verification steps. It exposes no execution path. Approval and execution enforcement belong to Task 06.
