# SentinelOps — Task 05 verification and recovery

29 November 2026 · AG-08 — Security Incident Triage Assistant

## Changes and failure analysis

Task 04's tool-selection schema admitted a metric request without a metric. A 10-minute dependency query also excluded the available topology. The verifier often withheld diagnosis while stating that more investigation was needed. These failures combined a contract mismatch, incomplete evidence coverage and model judgment under the original prompt. Task 05 validates full tool arguments before dispatch, provides bounded correction feedback, orders and prioritizes relevant observable evidence, and frames independent review around the best supported proximate mechanism. Minimum evidence checks reject generic-alert-only support, explicit missing telemetry used as support and contradictory citation assignments. [Failure analysis](../docs/task_04_failure_analysis.md) · [Verification workflow](../docs/hypothesis_verification.md)

Recovery plans record the verified cause, reviewed IDs, ordered actions, dependencies, suggested rollback where supported, current state, expected effects and verification steps. Deterministic preflight checks scope, evidence, prerequisites, ordering, duplicates, conflicts and compatibility. The simulator previews sequential effects on a copy and blocks dependent actions if an earlier prerequisite step fails. The report separates intended effects from predicted state and surfaces partial results and unresolved issues. [Recovery validation and preview](../docs/recovery_plan_validation.md)

## Verification and artifacts

- All 69 automated tests passed. Tests cover evidence-gate rejections, a supported cause with an unrelated gap, bounded argument correction, invalid plans, isolated partial previews, failed prerequisites and execution rejection. Ruff lint and format checks and uv dependency checks passed.
- All 74 dataset file SHA-256 checks passed. The manifest remains `e0c30bd73f5c622d04a97c107a14fbf8545a163462a4d42de8c7102cba3618f2`. The original Task 04 trace remains `32f4ac9953d5f438648708b0bff37c66692b1cb3050bfcefe4f5705d43ecaf8a`.
- Added `orchestration/recovery_plan.py`, `tests/test_recovery_plan.py`, `scripts/compare_development_traces.py` and the linked documents and captured traces. Updated the workflow, decision contracts, prompts, typed state, gateway preview contracts, simulator, tests and project context.

## Development comparison method

The same three development IDs were run with the installed `qwen2.5-coder:7b` and the existing default graph, inference and retry budgets. Task 05 changed prompts, evidence packing, schema preflight and deterministic validation. The assessment uses the three matched development annotations and the captured observations to judge proximate mechanism alignment. Elapsed times are measured from initialization through termination in each SQLite timeline. Call counts include every recorded model attempt and gateway invocation. Token sums use Ollama's reported counters.

```bash
uv run --locked python scripts/demo_investigations.py --output reports/task_05_development_traces.json --audit-db results/task_05_development.sqlite3
uv run --locked python scripts/compare_development_traces.py
```

The local inventory also contains `qwen3.5:latest`, `gemma4:latest`, and `llama3.2:latest`. No alternative is proposed on this comparison because the same model improved on the selected answerable cases after application changes. The remaining issues warrant evaluation under the existing protocol, with the original split and five comparison arms preserved. All model calls were confined to the three matched development cases.

## Observed before and after

| Case | Task 04 disposition | Task 05 disposition | Model calls | Tool calls | Elapsed time |
| --- | --- | --- | ---: | ---: | ---: |
| Straightforward cache failure | Incorrect abstention | Supported cache failure. Restart plan valid and preview applied. | 4 → 5 | 2 → 3 | 25.32 → 36.75 s |
| Multi-stage route revision | Incorrect abstention | Supported route mismatch at the proximate mechanism level. Preflight rejected both proposed gateway actions because the postconditions already held. | 4 → 5 | 2 → 2 | 26.81 → 38.98 s |
| Insufficient authentication evidence | Correct abstention | Correct final abstention. The reviewer endorsed a candidate, but the grounding gate rejected its use of missing telemetry as causal support. | 4 → 4 | 2 → 2 | 26.95 → 29.34 s |

Across these three cases, correctly supported final diagnoses rose from 0 to 2, incorrect final diagnoses remained 0, correct abstentions remained 1, and incorrect abstentions fell from 2 to 0. Invalid gateway calls fell from 1 to 0. All unique stored citations resolve to collected records in both captures. That provenance result is distinct from the model's incorrect semantic approval in the insufficient-evidence case. Reported prompt/output tokens rose from 9,233/1,372 to 15,280/1,881. One recovery plan was valid with a successful disposable preview, and one was invalid and blocked before preview. [Original Task 04 traces](investigation_demo_traces.json) · [Final Task 05 traces](task_05_development_traces.json) · [Machine-readable comparison](task_05_comparison.json)

## Readiness and remaining limits

Task 05 is ready for Task 06 integration review. The local model still mistook a data gap for evidence and proposed an invalid plan for the route incident. The gate contained both failures in the final capture. The data-gap check uses observable language and remains a limited heuristic. These matched development examples establish observed behavior for three cases only. Human approval and recovery execution enforcement await Task 06 approval.
