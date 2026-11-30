# Task 07 observed experimental results

## Development

| Arm | Complete / failed / incomplete | Exact cause / answerable | Answers / records | Class accuracy | Valid citations | Valid plans | Complete recoveries | Median / p95 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full SentinelOps | 8 / 0 / 0 | 0/8 | 7/8 | 5/8 | 13/13 | 0/6 | — | 37.97 / 46.56 |
| Multi-agent without verification | 8 / 0 / 0 | 0/8 | 8/8 | 5/8 | 14/14 | 0/8 | — | 37.56 / 45.90 |
| Rule-based | 8 / 0 / 0 | 0/8 | 6/8 | 5/8 | 6/6 | 5/5 | 4/5 | 0.04 / 0.06 |
| Single-agent tool user | 8 / 0 / 0 | 0/8 | 8/8 | 5/8 | 14/14 | 2/8 | 1/2 | 32.49 / 35.19 |
| Single-pass LLM | 8 / 0 / 0 | 0/8 | 0/8 | 0/8 | — | — | — | 14.98 / 26.34 |

## Held-out

| Arm | Complete / failed / incomplete | Exact cause / answerable | Answers / records | Class accuracy | Valid citations | Valid plans | Complete recoveries | Median / p95 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full SentinelOps | 12 / 0 / 0 | 0/10 | 12/12 | 6/12 | 22/22 | 4/12 | 3/4 | 41.13 / 45.36 |
| Multi-agent without verification | 12 / 0 / 0 | 0/10 | 12/12 | 6/12 | 21/21 | 3/12 | 2/3 | 33.74 / 43.54 |
| Rule-based | 12 / 0 / 0 | 0/10 | 6/12 | 5/12 | 6/6 | 6/6 | 6/6 | 0.04 / 0.05 |
| Single-agent tool user | 12 / 0 / 0 | 0/10 | 12/12 | 6/12 | 21/21 | 5/12 | 2/5 | 33.05 / 36.90 |
| Single-pass LLM | 12 / 0 / 0 | 0/10 | 0/12 | 0/12 | — | — | — | 13.54 / 19.95 |

Exact cause is normalized annotation-text match, a strict proxy. Citation validity measures ID provenance. Independent semantic grading and service-level cause adjudication remain pending.

## Paired held-out coverage and ablation

| Baseline | Paired n | Full minus baseline coverage | 95% bootstrap interval | Exact McNemar p | Median latency difference s |
| --- | ---: | ---: | --- | ---: | ---: |
| Rule-based | 12 | +0.500 | [+0.250, +0.750] | 0.0312 | 41.09 |
| Single-pass LLM | 12 | +1.000 | [+1.000, +1.000] | 0.0005 | 25.94 |
| Single-agent tool user | 12 | +0.000 | [+0.000, +0.000] | 1.0000 | 5.99 |
| Multi-agent without verification | 12 | +0.000 | [+0.000, +0.000] | 1.0000 | 7.23 |

Coverage differences indicate how often the systems answered. Full versus Multi-agent without verification is the direct verifier contrast. The shared recovery controls cannot be isolated by the planned arms.

The paired exact-text endpoint, relative effects where defined, and latency intervals are in the statistical artifacts.

The exact-text contrasts use 10 answerable scenario pairs per baseline.

## Representative failure cases

- **incorrect abstention, multi-stage not diagnosed** in Single-pass LLM, scenario `02342b2bc7d5147463eaf9b5`. Termination `fixed_packet_abstention`. Leading candidate `none`. Sample stored observations: Gateway backlog grew during a scheduled workload burst. Gateway CPU climbed before the gateway queue accumulated. [Prediction](../results/task_07/held_out/02342b2bc7d5147463eaf9b5/2/result.json)
- **invalid or unsupported recovery plan** in Single-agent tool user, scenario `02342b2bc7d5147463eaf9b5`. Termination `recovery_plan_invalid`. Leading candidate `Gateway performance degradation under load`. Sample stored observations: Gateway backlog grew during a scheduled workload burst. Gateway CPU climbed before the gateway queue accumulated. [Prediction](../results/task_07/held_out/02342b2bc7d5147463eaf9b5/3/result.json)
- **answered insufficient case, potentially unnecessary plan** in Single-agent tool user, scenario `260007bb89d92eed104b6bae`. Termination `recovery_plan_invalid`. Leading candidate `Misconfiguration`. Sample stored observations: Gateway alerts combined errors and authorization warnings. Only an aggregate remains and request linkage is unavailable. [Prediction](../results/task_07/held_out/260007bb89d92eed104b6bae/3/result.json)
- **partial recovery** in Single-agent tool user, scenario `8f8b84bffec1f7ef0eb90e16`. Termination `recovery_preview_applied`. Leading candidate `Synthetic account compromise`. Sample stored observations: Previously inactive synthetic subject opened new sessions. Synthetic operator marked the subject as unexpected after directory reconciliation. [Prediction](../results/task_07/held_out/8f8b84bffec1f7ef0eb90e16/3/result.json)

## Artifacts

- [Development metrics](../results/task_07/analysis/development_metrics.json)
- [Held-out metrics](../results/task_07/analysis/held_out_metrics.json)
- [Paired statistics](../results/task_07/analysis/held_out_paired.json)
- [Stratified metrics](../results/task_07/analysis/held_out_categories.json)
- [Held-out failure tags](../results/task_07/analysis/held_out_failures.json)
- [Held-out coverage figure](../results/task_07/analysis/held_out/accuracy_coverage.svg)
- [Paired ablation figure](../results/task_07/analysis/held_out/paired_ablation.svg)
- [Configuration freeze](../results/task_07/freeze.json)
- [Artifact checksums](../results/task_07/artifact_manifest.json)
