# SentinelOps — Task 08 dashboard and end-to-end integration

## Delivered

The dashboard includes Command Center, Incident Investigation, Agent Observatory, Evidence Explorer, Recovery Control Center, Experimental Analytics, Safety and Audit Logs, and System Information. It connects to the existing local workflow and recovery approval gateway. The dark operations interface provides a service topology, observed telemetry, structured timelines, plan review, audit filters, and frozen results with paired intervals and failure categories. [User guide](../docs/dashboard_user_guide.md) · [Architecture](../docs/dashboard_architecture.md)

```bash
uv sync --locked --extra dashboard --extra telemetry
uv run --locked --extra dashboard --extra telemetry streamlit run src/sentinelops/dashboard/app.py
```

## Observed verification

- A local browser started Live Investigation against the installed `qwen2.5-coder:7b`, observed its progress and downloaded its trace. The selected cache case took 39.80 seconds, with five valid model calls and two successful diagnostic calls. Independent verification supported “Cache Service Failure.” Recovery validation rejected the proposed containment action as insufficiently supported for the availability diagnosis, so this run created no approval request. [Live screen](../docs/screenshots/09-live-investigation.png) · [Browser-exported trace](task_08_live_dashboard_trace.json)
- The recorded mode displayed the matching Task 05 investigation and Task 06 approved recovery, with the original request, preview, verification and before/after cache state. No model inference occurred during recorded browsing. [Recovery screen](../docs/screenshots/05-recovery-control-center.png) · [Original approval review](../docs/screenshots/10-recorded-approval-review.png)
- Automated UI and integration tests exercised the credential form, explicit confirmation, approval and rejection, unauthorized and replay denial, read-only preview, separate session databases and safe export. These recovery tests used newly isolated copies of the preserved verified scenario, with no infrastructure action outside the simulator.
- Task 07 analytics show all five arms, 40 live development cohort records and 60 held-out records from saved artifacts. Exact text and citation provenance are identified as proxies, with independent semantic review pending. [Analytics screen](../docs/screenshots/06-experimental-analytics.png)
- All 102 tests, lint, formatting, dependency checks, and all 74 dataset and 820 experiment SHA-256 checks passed. The dashboard verified the frozen artifacts from the browser without rerunning evaluation. [System screen](../docs/screenshots/08-system-information.png)

## Deliverables and limits

[All eight page screenshots and walkthrough](../docs/dashboard_walkthrough.md) · [Session isolation and security](../docs/dashboard_security.md) · [Machine-readable checks](task_08_dashboard_checks.json)

The live dashboard assumes the trusted loopback host and configured local operator used by the approval service. Browser workspaces are temporary, and their live artifacts can be downloaded before ending the session. Public authentication, resilient user storage and shared-resource quotas are deployment work. The model can abstain or produce an invalid recovery plan. The fresh demonstration exercised the insufficient-support gate. Previous investigation, research and benchmark records remain intact.

Task 08 is complete. Task 09 awaits approval.
