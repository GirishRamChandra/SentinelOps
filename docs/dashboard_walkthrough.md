# Dashboard demonstration walkthrough

1. In **Recorded Demonstration**, select Cache health alert. Command Center shows the fixture services and captured recovery outcome.
2. Open Incident Investigation and Agent Observatory. Inspect the accepted hypothesis, source observations and real structured timeline from Task 05.
3. Open Evidence Explorer. Search for a recorded observation or select Only cited evidence, then inspect the associated ID.
4. Open Recovery Control Center. The completed Task 06 synthetic recovery shows its original preview and before-and-after process state.
5. Open Experimental Analytics. Compare all five held-out arms, then switch to Development. The paired tab shows intervals, and the failure tab includes the observed incorrect abstentions and recovery-plan failures.
6. Open Safety and Audit Logs and filter recovery events. System Information can verify the frozen manifests.
7. To run actual inference, switch to Live Investigation and start a case in Incident Investigation. The workflow advances using local Ollama and the timeline updates from persisted events.
8. If a valid preview yields a pending request, inspect the fingerprint, prerequisites and effects in Recovery Control Center. Authenticate and explicitly approve, reject or cancel. A run with an invalid plan or an abstention has no approvable request.

## Browser captures

- [Command Center](screenshots/01-command-center.png)
- [Incident Investigation](screenshots/02-incident-investigation.png)
- [Agent Observatory](screenshots/03-agent-observatory.png)
- [Evidence Explorer](screenshots/04-evidence-explorer.png)
- [Recovery Control Center](screenshots/05-recovery-control-center.png)
- [Experimental Analytics](screenshots/06-experimental-analytics.png)
- [Safety and Audit Logs](screenshots/07-safety-and-audit-logs.png)
- [System Information](screenshots/08-system-information.png)
- [Actual live investigation](screenshots/09-live-investigation.png)
- [Captured operator approval review](screenshots/10-recorded-approval-review.png)

The live capture diagnosed a cache service failure and rejected the proposed containment action as insufficiently supported. The separate approval capture opens the historical review that led to the recorded synthetic cache restart.

To reproduce the browser captures, launch the local app with `--server.port 8508` and run `node scripts/capture_dashboard.mjs --recorded-only` from the workspace root using Node 22 and an installed Brave browser. Omitting the flag also performs a fresh development-only live investigation and saves its exported trace.
