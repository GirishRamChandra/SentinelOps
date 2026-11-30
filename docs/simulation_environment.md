# Synthetic simulation environment

The fixture models a gateway, authentication service, backend, database, cache, worker, monitoring service and deployment service. Gateway traffic depends on auth and backend. Backend uses database, cache and worker. Auth and worker depend on database. Monitoring has a fixture-specific subset of edges. Records reference the topology at alert time.

Load a trusted fixture's bytes with `load_snapshot`, then construct `FixtureDiagnostics(snapshot)`. The diagnostic instance is bound to that case. Requests select a synthetic service and a half-open UTC-compatible time window. Queries return up to the requested number of most recent matching evidence records in time order. Log matching is literal and case-insensitive. Metrics return structured samples that preserve the pre-alert baseline and observed measurements. Security correlation selects recorded event groups by type. Configuration and network summaries are typed evidence returned through that security view. An application can create the initial alert from the snapshot's service, time and summary. Fixture state and evaluator metadata should stay out of agent state.

## Recovery rules

Actions target a service in the fixture. Each action requires a change to its relevant field and returns a postcondition check and potential side effect. Side effects are described in the outcome; the simulator models only the corresponding state fields.

| Action | Additional prerequisites | Expected effect and verification | Potential side effect |
| --- | --- | --- | --- |
| Suspend account | Auth target | `account_enabled=false` | Future synthetic sign-ins blocked |
| Revoke sessions | Auth target | `sessions_active=false` | Existing sessions ended |
| Isolate service | Target outside critical service set | `connected=false` | Dependency connectivity removed |
| Restore previous configuration | Prior artifact available | `config_valid=true` | Prior settings restored |
| Roll back release | Prior artifact available | `release_healthy=true` | Current release removed |
| Restart service | Restart can complete | `process_healthy=true` | Brief interruption |
| Correct access policy | Policy field currently invalid | `policy_valid=true` | Permission decisions change |
| Restore service capacity | Capacity currently abnormal | `capacity_normal=true` | Capacity allocation changes |

Pass `FixtureRecovery.snapshot_id` as the plan's versioned ID. `preview` computes outcomes on a copy and uses the fixture's alert time for deterministic check timestamps. Scope errors and redundant actions are rejected. Unavailable artifacts or failed restarts yield failed outcomes. The legacy execution envelope now fails closed. Durable mutations are handled only through the [human approval gateway](human_approval.md).

The disposable simulator is in-memory. Approved sessions use isolated state persisted by the safety gateway. It reads synthetic fixtures and makes no infrastructure calls. It approximates effects with flags and does not propagate changes through the dependency graph, emit post-recovery telemetry or model concurrent operators.
