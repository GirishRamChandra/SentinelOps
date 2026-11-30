# SentinelOps — Task 01 foundation report

29 November 2026 · AG-08 — Security Incident Triage Assistant

## Environment

| Capability | Verified |
| --- | --- |
| Python and tooling | CPython 3.12.16 selected through uv 0.13.10. System Python is 3.14.4. Git 2.53.0 is installed. |
| Workspace | The sandbox exposes an empty read-only `.git` directory and Git cannot detect a repository. The foundation files are available in the local workspace. |
| CPU and memory | 16 logical CPUs, 22 GiB RAM with about 12 GiB available at inspection, and 8 GiB swap. |
| GPU | RTX 5050 Laptop GPU with 8,151 MiB total and 7,696 MiB free at inspection. NVIDIA driver 595.99.02. |
| Local inference | Ollama client 0.20.2. The local service listed `qwen2.5-coder:7b` and its `:latest` alias (4.7 GB, same model ID), `qwen3.5:latest` (6.6 GB), `gemma4:latest` (9.6 GB), and `llama3.2:latest` (2.0 GB). |

Use the installed `qwen2.5-coder:7b` as the initial candidate and `llama3.2:latest` as the lower-memory candidate. Actual context-window memory use, structured-output reliability and inference throughput remain unmeasured.

## Deliverables

- `PROJECT_CONTEXT.md` and `README.md` establish scope, local setup and document navigation.
- `pyproject.toml`, `uv.lock`, `.python-version`, `.env.example` and `.gitignore` define the toolchain and workspace defaults.
- `src/sentinelops/` contains the eight package boundaries, typed investigation state and six diagnostic and preview interface specifications. `tests/test_contracts.py` covers validation and initial state.
- `configs/`, `data/`, `notebooks/`, `scripts/`, `results/` and `deploy/` establish the requested layout.
- [Architecture](../docs/architecture.md) includes both Mermaid diagrams. [Safety model](../docs/safety_model.md) specifies capability checks, audit events and approval.
- [Research plan](../docs/research_plan.md), [evaluation protocol](../docs/evaluation_protocol.md) and [roadmap](../docs/development_roadmap.md) capture the literature matrix, comparative study and later milestones.

## Architecture and study

The planned LangGraph controller gives Investigation and Verification a bounded loop over synthetic diagnostic reads. Verification may ask for more evidence, accept a supported claim or abstain. Recovery Planning follows a supported diagnosis and checks its proposal through a disposable preview. A version-bound human approval gates simulated execution. SQLite is planned for checkpoints and an ordered audit trail.

The study asks whether adaptive retrieval improves diagnosis, whether independent verification improves support and abstention, and whether simulation catches invalid recovery plans. Proposed contributions are the evaluation protocol, typed evidence trail and controlled ablations. The literature establishes precedent for independent challenge, and broader novelty remains unverified.

The five comparison arms are rules, single-pass LLM, one adaptive tool-using agent, multi-agent with verification removed, and the full architecture. The proposed suite has 36 scenarios across six families, with 24 development and 12 held-out scenarios. Runtime sees synthetic observations. Evaluator-only manifests hold the labels. Score diagnosis, evidence, severity, recovery, abstention, cost and approval outcomes. No experimental measurements were collected.

## Verification

| Check | Result |
| --- | --- |
| Locked dashboard-inclusive environment | `uv sync --locked --offline --extra dashboard --check` passed with 69 installed packages. |
| Dependency resolution and compatibility | `uv lock --check --offline` and `uv pip check` passed. |
| Pytest | 6 passed. |
| Ruff | Lint and format checks passed. |
| Runtime imports | LangGraph, SQLite 3.54.1, Streamlit, Plotly and Pandas imported successfully. |

Task 01 is ready for review. Runtime graph execution, fixture generation, recovery enforcement and benchmarking are future milestones. The model, evidence rubric and held-out curation process remain open. Task 02 awaits approval.
