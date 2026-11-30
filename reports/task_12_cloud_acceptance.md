# SentinelOps cloud acceptance

Acceptance date: 30 November 2026. Checks ran in a fresh Chromium session against the deployed Streamlit application, inside the hosting wrapper's application frame. The browser navigated through the dashboard sidebar. [Hosted app](https://sentinelops1.streamlit.app)

| Public route | Observed result | Hosted screenshot |
| --- | --- | --- |
| Command Center | Service inventory and Plotly topology rendered. The mode selector offered Recorded Demonstration only. | [Capture](../docs/screenshots/hosted/01-command-center.png) |
| Incident Investigation | Recorded diagnosis and collected-evidence summary rendered. Live start and operator controls were absent. | [Capture](../docs/screenshots/hosted/02-incident-investigation.png) |
| Agent Observatory | Recorded role activity and investigation timeline rendered. | [Capture](../docs/screenshots/hosted/03-agent-observatory.png) |
| Evidence Explorer | Synthetic records and evidence IDs rendered. | [Capture](../docs/screenshots/hosted/04-evidence-explorer.png) |
| Recovery Control Center | Recorded recovery outcome and simulated changes rendered. Credential input and approval or rejection controls were absent. | [Capture](../docs/screenshots/hosted/05-recovery-control-center.png) |
| Experimental Analytics | Held-out view showed 60 terminal records and a Plotly comparison. The paired comparisons and failure analysis tabs opened. | [Capture](../docs/screenshots/hosted/06-experimental-analytics.png) |
| Safety and Audit Logs | Recorded events and JSON and CSV export controls rendered. | [Capture](../docs/screenshots/hosted/07-safety-and-audit-logs.png) |
| System Information | The hosted verification control reported 13 of 13 public SHA-256 checks matched. | [Capture](../docs/screenshots/hosted/08-system-information.png) |

The repository's public entry point forces recorded-only mode. Local backend regression tests exercise the live-investigation and recovery-decision refusals in that profile. Hosted acceptance covered the public interface and used only the recorded fixtures.

The submission verification passed 103 regression tests, Ruff lint and formatting checks, all 74 dataset hashes, and all 820 experimental artifact hashes. The frozen evaluation was not rerun. The full experimental archive and local databases remain outside Git. Independent human semantic evaluation remains pending.
