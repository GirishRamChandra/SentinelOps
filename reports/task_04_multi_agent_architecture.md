# SentinelOps — Task 04 multi-agent architecture

29 November 2026 · AG-08 — Security Incident Triage Assistant

## Implemented workflow

Investigation chooses diagnostic reads from the current evidence and proposes up to three cited candidates. Verification runs in a fresh model context and returns support, contradiction, a follow-up read or insufficient evidence. Recovery planning uses verified citations to propose allowlisted actions with preconditions and side effects, then requests a disposable preview. LangGraph controls conditional routing, retries, six independent limits and explicit terminal dispositions. The agent graph has no state-changing recovery route. [Workflow, role matrix and Mermaid diagrams](../docs/multi_agent_workflow.md)

The Ollama transport uses loopback and schema-guided JSON selection. Model decisions are validated before their use. The existing gateway enforces dispatch scope and permissions, validates evidence references and records sanitized tool calls. The run timeline captures structured decisions, tool and model timings, available token counts and termination reasons. [Model provider and prompts](../docs/model_provider.md) · [State and audit](../docs/investigation_state.md)

## Verification and delivered files

All 54 tests passed. They cover adaptive tool selection with a scripted provider, multiple graph routes, separate verification context, reinvestigation and abstention, citation rejection, invalid arguments, unauthorized choices, timeout and malformed output handling, state isolation, non-mutating previews and SQLite audit. Ruff lint and format checks, locked dashboard-inclusive sync, lock freshness and dependency compatibility passed.

All 74 frozen dataset files matched SHA-256 checks and deterministic regeneration. The manifest hash remains `e0c30bd73f5c622d04a97c107a14fbf8545a163462a4d42de8c7102cba3618f2`. The evaluation protocol remains unchanged.

- Added `agents/provider.py`, `agents/decisions.py`, `agents/prompts.py`, `orchestration/workflow.py`, `orchestration/workflow_state.py` and `observability/investigation_audit.py` under `src/sentinelops/`.
- Updated diagnostic response normalization for typed state round-trips. Added `tests/test_workflow.py`, `tests/test_model_provider.py` and the local demonstration script.
- Added the technical documents and trace artifacts linked in this report. Updated `PROJECT_CONTEXT.md` and `README.md`.

## Actual Ollama development demonstration

The installed `qwen2.5-coder:7b` was available on loopback. A live schema-guided smoke call selected `log_search` for the cache service in 1.24 seconds, with 40 prompt and 18 output tokens. The final three cases produced 12 schema-valid workflow decisions in 2.67–15.45 seconds per call, with a 4.32-second median. The trace includes per-attempt latency and token counts. [Recorded development traces](investigation_demo_traces.json)

| Case | Model-selected follow-up after initial log search | Candidates | Disposition |
| --- | --- | ---: | --- |
| Straightforward | Metric analysis. The gateway rejected the missing metric argument. | 2 | Verifier abstained |
| Multi-stage | Dependency inspection. The query returned no matching edges. | 3 | Verifier abstained |
| Insufficient evidence | Security event correlation. The gateway returned one record. | 3 | Verifier abstained |

All three initial log searches succeeded. The follow-up choices varied with each case, and one failed tool-specific validation despite matching the general decision schema. Each verifier returned `insufficient_evidence`, including both cases labeled answerable in the development suite. Live autonomous recovery planning was therefore never reached in these three runs.

In a separate real-model recovery probe, the planner received a curator-supplied, fixture-grounded finding, cited a cache process observation, and proposed `restart_service`. Its disposable preview reported `applied`. The model call took 9.23 seconds with 517 prompt and 154 output tokens. The probe exercises the local model and preview interface. The scripted end-to-end tests exercise automatic routing into the same planning and preview path. [Standalone recovery probe](investigation_recovery_probe.json)

Earlier development attempts exposed premature abstention, uncollected citations and duplicate diagnostic choices. The gateway and graph blocked invalid citations and repeated requests. The final implementation uses a tool-only initial decision and constrains the corroboration schema to a distinct diagnostic type. These are developmental demonstrations and do not estimate model performance on the frozen experiment. [Development attempt history](investigation_demo_development_history.json)

## Limits and readiness

The implementation is ready for Task 05 integration after approval. The current model's over-abstention on answerable cases and its incomplete tool arguments limit demonstrated end-to-end reliability. Human approval, durable graph checkpoints, model evaluation and the dashboard remain later milestones. Task 05 has not begun.
