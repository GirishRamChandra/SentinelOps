# SentinelOps — Task 02 dataset and simulation report

29 November 2026 · AG-08 — Security Incident Triage Assistant

## Frozen corpus

Implemented 36 scenarios with 24 development and 12 held-out cases across six families, and generated 1,596 synthetic evidence records. The dataset contains 30 answerable and six insufficient-evidence cases.

| Incident category | Development | Held out | Total |
| --- | ---: | ---: | ---: |
| Availability | 6 | 2 | 8 |
| Benign | 2 | 0 | 2 |
| Compromised account | 1 | 1 | 2 |
| Configuration | 3 | 2 | 5 |
| Deployment security | 2 | 1 | 3 |
| Expired credentials | 1 | 0 | 1 |
| Network anomaly | 1 | 1 | 2 |
| Privilege change | 1 | 1 | 2 |
| Revoked credentials | 0 | 1 | 1 |
| Suspicious API | 1 | 1 | 2 |
| Suspicious authentication | 1 | 0 | 1 |
| Unauthorized access | 1 | 0 | 1 |
| Unknown | 4 | 2 | 6 |

There are 4 low, 13 medium, 16 high and 3 critical severities. Complexity counts are 9 straightforward, 12 multi-stage, 9 misleading and 6 insufficient.

## Delivered and verified

- `scripts/scenario_catalog.txt` and `scripts/generate_dataset.py` define and reproduce the corpus. [Dataset card](../docs/dataset_card.md)
- `data/runtime/` contains 36 runtime snapshots. `data/evaluator/` contains 36 annotations and two split lists. Tests exercise runtime schema rejection of evaluator data, typed diagnostic projection and disjoint split and topology assignments. [Annotation specification](../docs/ground_truth_annotations.md)
- `data/manifest.json` verifies all 74 fixture, annotation and split files. Regeneration matched their bytes and the verifier detected a modified fixture. The manifest's SHA-256 is `e0c30bd73f5c622d04a97c107a14fbf8545a163462a4d42de8c7102cba3618f2`.
- Simulation code covers eight fictional services, scoped diagnostic reads, non-mutating recovery preview, and versioned in-memory transitions. Eight allowlisted action types cover suspend, revoke, isolate, restore config, roll back, restart, correct policy and restore capacity. Tests exercise rejected, failed and partial plans, digest mismatch and stale replay. [Simulation documentation](../docs/simulation_environment.md)
- The analysis script produced eight vector SVGs and a JSON summary. The two JSON Schemas are in `docs/schemas/`. [Dataset analysis](../docs/dataset_analysis.md)
- The complete suite passed with 16 tests. Ruff lint and format checks, locked sync with dashboard extras, lock verification and dependency compatibility checks passed.

## Limits and readiness

The small curated holdout has no benign-labeled cases and more multi-stage cases proportionally than development. Distinct monitoring topologies can signal split membership. The package's runtime interface reads one validated snapshot at a time. A future benchmark runner must mount runtime data only and keep curator and evaluator assets out of agent inputs. Recovery models local state flags and runs in one process. Human approval authentication and enforcement belong to later work.

The dataset and simulator are ready for Task 03 integration after approval. No LLM benchmark was run.
