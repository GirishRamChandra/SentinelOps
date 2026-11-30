# SentinelOps

**Evidence-grounded incident investigation and human-approved synthetic recovery.**

SentinelOps is a local research system for investigating synthetic software and security incidents. It studies whether adaptive diagnostic tool use and independent verification improve incident triage, and whether guarded recovery can stay within a reviewed simulation plan. The Streamlit dashboard exposes the evidence, decisions, and limitations of that workflow across eight pages.

The public app serves recorded synthetic investigations and frozen results. [Open the live Streamlit demonstration](https://sentinelops1.streamlit.app)

![SentinelOps Command Center showing the synthetic service map and incident health](docs/screenshots/01-command-center.png)

## What it implements

- Six read-only diagnostic capabilities scoped to a synthetic fixture, including a disposable recovery preview.
- A LangGraph investigation loop with an investigator, a separate verifier, and a recovery planner. Typed decisions, provenance checks, retry limits, and abstention keep the workflow inspectable.
- A deterministic recovery gate that binds explicit operator approval to a scenario, session, plan fingerprint, and state revision. Recovery affects only isolated simulated state.
- A frozen five-arm experiment, an offline analysis notebook, and a dashboard for live local investigation and recorded demonstrations.

```mermaid
flowchart LR
    A[Synthetic alert] --> I[Investigator]
    I --> T[Scoped diagnostic gateway]
    T --> I
    I --> V[Independent verifier]
    V -->|More evidence| I
    V -->|Insufficient| X[Abstain]
    V -->|Supported| P[Recovery planner]
    P --> D[Deterministic preflight and preview]
    D --> H[Authenticated human decision]
    H -->|Explicit approval| S[Isolated simulator]
    S --> C[Post-recovery verification]
    T --> L[(Local audit)]
    H --> L
    C --> L
```

Python 3.12, uv, Pydantic, LangChain Core, LangGraph, SQLite, Streamlit, Plotly, and pandas provide the runtime. Local inference uses the existing Ollama `qwen2.5-coder:7b` model. OpenTelemetry spans are optional and local.

## Run locally

```bash
uv sync --locked --extra dashboard --extra telemetry
uv run --locked --extra dashboard --extra telemetry streamlit run src/sentinelops/dashboard/app.py
```

Open the loopback URL printed by Streamlit. Recorded Demonstration works without Ollama inference. Live Investigation requires the installed Qwen model and an available local Ollama service. For live approval, configure a local operator as described in the user guide. [Dashboard user guide](docs/dashboard_user_guide.md) · [Screenshots](docs/dashboard_walkthrough.md) · [Four-minute demonstration](docs/four_minute_demo.md)

## Frozen research results

The dataset contains 36 scenarios and 1,596 evidence records, with 24 development and 12 held-out scenarios. The held-out evaluation completed all 60 scenario–arm runs. The live development comparison contains 40 cohort runs. Engineering checks exercised all 24 development fixtures.

| Held-out arm | Answered | Exact cause text, answerable cases | Valid plans | Median latency |
| --- | ---: | ---: | ---: | ---: |
| Rule-based | 6/12 | 0/10 | 6/6 | 0.04 s |
| Single-pass LLM | 0/12 | 0/10 | — | 13.54 s |
| Single-agent tool user | 12/12 | 0/10 | 5/12 | 33.05 s |
| Multi-agent without verification | 12/12 | 0/10 | 3/12 | 33.74 s |
| Full SentinelOps | 12/12 | 0/10 | 4/12 | 41.13 s |

Full SentinelOps and both adaptive baselines answered both insufficient-evidence incidents. Independent verification added 7.23 seconds of median paired latency compared with the no-verifier arm. The sample provides no evidence of a diagnostic accuracy improvement. Exact text matching is a strict proxy, and valid citation IDs alone cannot establish evidentiary support. Independent human semantic grading remains pending. The synthetic scenarios and single local model limit generalization. [Observed results and paired comparisons](reports/task_07_observed_results.md) · [Evaluation protocol](docs/evaluation_protocol.md) · [Research plan](docs/research_plan.md)

## Reproduction and publication

Run the tests from a clean checkout with the locked environment:

```bash
uv run --locked --extra dashboard --extra telemetry pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv pip check
```

The checkout includes synthetic fixtures, archived demonstrations, and frozen dashboard aggregates. Restoring the full Task 07 archive is necessary for the original 820-file verification and offline figure regeneration. The Community Cloud entry point provides recorded-only synthetic demonstrations and requires no model service or operator credential. [Reproduction guide](docs/reproduction.md) · [Deployment preparation](docs/deployment_preparation.md) · [Final audit](reports/task_09_final_audit.md)

## Documentation and contribution

- Final academic project report [PDF](reports/SentinelOps_Final_Report.pdf) · [Editable DOCX](reports/SentinelOps_Final_Report.docx)
- [Cloud acceptance and hosted screenshots](reports/task_12_cloud_acceptance.md)
- [Architecture](docs/multi_agent_workflow.md) and [dashboard integration](docs/dashboard_architecture.md)
- [Dataset card](docs/dataset_card.md) and [tool API](docs/diagnostic_tools.md)
- [Human approval](docs/human_approval.md), [recovery safety](docs/recovery_execution_safety.md), and [session isolation](docs/dashboard_security.md)
- [Contribution guide](CONTRIBUTING.md), [MIT license](LICENSE), and [third-party notices](THIRD_PARTY_NOTICES.md)
