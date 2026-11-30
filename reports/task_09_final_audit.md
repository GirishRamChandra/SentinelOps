# SentinelOps — Task 09 final engineering audit

30 November 2026 · AG-08 — Security Incident Triage Assistant

## Application and safety

The desktop loopback browser smoke opened all eight pages, followed a real Ollama investigation, and downloaded its trace. Qwen2.5-Coder 7B diagnosed a cache service failure after five valid model calls and two successful diagnostic calls. It proposed no justified recovery in this audit run. The captured prior approval and execution remain available in Recorded Demonstration. The staged recorded-only bundle opened all eight pages at a 390 × 844 viewport across two browser passes. The initial multi-tab mobile pass timed out waiting for System Information. That page passed a focused retry and verified the 13 packaged assets.

The regression suite exercises authenticated approval and rejection, unauthorized and replay denial, stale binding, separate session state, non-mutating previews, reference validation and redacted exports. The public entry point and backend refuse inference and approval, including when a local operator credential is present. Execution paths remain confined to the synthetic simulator.

## Verification

| Check | Result |
| --- | --- |
| Automated suite | 103 passed in the working tree and 103 passed from a clean export of the staged Git index |
| Code and dependencies | Ruff lint and format, locked installation check, lock freshness and dependency compatibility passed |
| Dependency advisories | `uv audit --locked` found no known vulnerabilities or adverse statuses in 73 packages at audit time |
| Frozen integrity | All 74 dataset checksums, 820 experiment artifact hashes and frozen acquisition source hashes matched. The saved held-out audit still records 60 terminal runs. |
| Sensitive-information review | Zero matches in the release-signature scan of candidate files and local results. The scan targets recognizable credential patterns, personal email addresses and private home paths. Ten screenshots were inspected visually and checked for common author, description, location and EXIF metadata. Pattern checks cannot exclude every possible sensitive string. |
| Public deployment | Staged and smoke-tested locally. Hosted runtime, Groq behavior, cloud quotas and concurrent public load remain unverified. |

## Research and release disposition

The strict held-out exact-text proxy was 0/10 for every arm. Full SentinelOps answered both insufficient-evidence cases, and four of its twelve plans passed validation. Independent verification added time without showing an accuracy gain. Blinded human semantic evaluation is pending. All benchmark values and original captured records were preserved.

The publication checkout contains source, synthetic fixtures, captured demonstration reports and dashboard aggregates. The full local 820-file archive remains outside Git. The separate recorded-only bundle excludes evaluator labels, raw run material, databases and operator settings. Fresh local releases should run the audit against the files actually staged for sharing. Streamlit Community Cloud is the proposed free hosting route. Groq was assessed for compatibility separately from the local research benchmark.

- [Deployment preparation](../docs/deployment_preparation.md)
- [Reproduction guide](../docs/reproduction.md)
- [Four-minute walkthrough](../docs/four_minute_demo.md)
- [Submission checklist](../docs/submission_checklist.md)
- [Dashboard screenshots](../docs/dashboard_walkthrough.md)

The repository is prepared for local handoff under a generic author identity. Publication, remote configuration and hosted deployment await explicit approval. Task 10 has not begun.
