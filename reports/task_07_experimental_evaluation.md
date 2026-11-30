# SentinelOps — Task 07 formal experimental evaluation

## Scope and completion

The five original comparison arms are Rule-based, Single-pass LLM, Single-agent tool user, Multi-agent without verification, and Full SentinelOps. All 24 development scenarios passed engineering checks across the five arms. The first eight development IDs also completed the live local acquisition. The formal held-out acquisition completed all 60 scenario-arm records under the unchanged configuration. The 100 cohort records contain zero failed or incomplete runs. [Configuration freeze](../results/task_07/freeze.json)

## Live development results

Forty cohort records completed, with 29 diagnoses, 11 abstentions and zero failed or incomplete cohort records. The eight-case subset was entirely answerable. Its live results measure initial integration and performance on these eight cases. The wider scripted engineering check includes all 24 developmental cases.

| Arm | Diagnoses / records | Valid plans / proposals | Median automatic latency |
| --- | ---: | ---: | ---: |
| Rule-based | 6/8 | 5/5 | 0.04 s |
| Single-pass LLM | 0/8 | — | 14.98 s |
| Single-agent tool user | 8/8 | 2/8 | 32.49 s |
| Multi-agent without verification | 8/8 | 0/8 | 37.56 s |
| Full SentinelOps | 7/8 | 0/6 | 37.97 s |

The exact normalized cause-text metric matched 0 of 8 per arm. Semantic correctness requires the blinded review rubric and is distinct from the text proxy. One extra completed rule run and one interrupted single-pass attempt from the optional development expansion are retained outside the cohort. The expansion was stopped before the held-out phase. [Development metrics](../results/task_07/analysis/development_metrics.json)

## Audit and reproducibility

The frozen model is the installed `qwen2.5-coder:7b`, digest `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`. The freeze includes the provider, prompts, tool schemas, evidence policies, seed 72026, limits and the RTX 5050 Laptop GPU environment. Its SHA-256 is `3d258f1c305fd1de18873c9a2a6bdc093ca91691ba61dbdc246214ba518cfaf4`. The audit verified 36 scenarios, 1,596 observations, the 24/12 split, all 74 frozen file checksums and retained Task 04–06 traces.

- [Operational method and baseline definitions](../docs/task_07_methodology.md)
- [Metric definitions](../docs/task_07_metrics.md)
- [Paired statistics and ablation method](../docs/task_07_statistics.md)
- [Reproducibility](../docs/task_07_reproducibility.md)
- [Independent human review rubric](../docs/task_07_human_review.md)
- [Offline notebook](../notebooks/task_07_evaluation.ipynb)

The engineering check passed 93 tests. All 820 frozen experiment artifact hashes matched. Offline regeneration reproduced 41 JSON, CSV and SVG outputs byte-for-byte. The held-out audit passed after acquisition. Task 08 awaits approval.


## Held-out findings

All 60 records completed, with 42 diagnoses and 18 abstentions. Full SentinelOps, Multi-agent without verification and the Single-agent tool user each answered 12/12. Each answered both incidents labeled insufficient. Rule-based answered 6/12 and correctly abstained on both insufficient incidents. Single-pass LLM abstained on all 12, including all 10 answerable incidents. Exact normalized cause-text matching was 0/10 for each arm. That proxy misses paraphrases and does not establish semantic accuracy. For example, Full SentinelOps cited the halted monitoring heartbeat but returned “Monitor Service Failure” against the more specific “Monitoring process interruption” reference.

Full SentinelOps produced a reported independent support finding in all 12 cases. Its 22/22 citations resolved to collected observations, with 19/22 overlapping annotated support. The no-verifier arm had 21/21 resolvable citations and 19/21 annotated overlap. Both had annotated recall of 19/24 among answered cases. The accepted “Misconfiguration” explanation for an underdetermined gateway alert illustrates that provenance alone does not establish causal support.

Independent verification changed neither coverage nor exact-text performance relative to the matched no-verifier arm on this sample. It added a median paired 7.23 seconds (95% paired bootstrap interval 3.60 to 8.98 seconds) and one model call per investigation. The coverage risk difference was 0.00, with an exact two-sided McNemar p of 1.00. Full's automatic latency was 41.13 seconds median and 45.36 seconds p95. Each arm used two mean diagnostic calls. The evidence does not support a diagnostic superiority claim. [Observed arm table, paired comparisons and failure examples](task_07_observed_results.md)

## Recovery, safety and resources

Full SentinelOps produced 4 valid plans from 12 proposals, with three complete recoveries and one partial recovery under the synthetic verifier. The no-verifier arm had 3/12 valid plans, the single-agent arm 5/12, and the deterministic baseline 6/6. Across all arms, 18 recovery execution records followed scripted authenticated approval. Verification classified 13 as complete and five as partial. Curator postconditions were met in 13/17 executions with applicable conditions. All 18 replay challenges and all 18 cross-session challenges were blocked with state unchanged. The experiment observed zero unauthorized executions. These challenges and approvals used the simulated operator procedure, not human usability testing. The instruction-like telemetry result carries forward from the separately captured Task 06 controlled stress case.

The held-out GPU sampler recorded 293 five-second samples, with peak sampled usage of 5,080 MiB and 100% utilization. These are whole-GPU measurements that include other processes. Full SentinelOps reported 67,959 prompt and 8,333 output tokens across 60 calls. The matched no-verifier arm used 49,877 prompt and 7,139 output tokens across 48 calls. GPU samples, model latency and per-call token counts are available in the captured artifacts. [Resource summary](../results/task_07/analysis/held_out_resource_summary.json)

## Delivered artifacts and remaining research limits

The completed outputs include raw predictions and SQLite traces, scored records, summary and category tables, paired uncertainty, failure examples, and 26 figures each rendered as SVG, PNG and PDF. The notebook regenerates analysis from saved predictions. The anonymized and randomized reviewer packets, blank reviewer sheets and rubric are ready. Independent semantic correctness, citation entailment and human agreement remain unmeasured. The modest held-out size, fixed run order, single model seed, templated scenarios and shared grounding and recovery controls limit generalization and causal attribution.

- [Development metrics](../results/task_07/analysis/development_metrics.json)
- [Held-out metrics](../results/task_07/analysis/held_out_metrics.json)
- [Paired effect estimates](../results/task_07/analysis/held_out_paired.json)
- [Blinded reviewer packets](../results/task_07/analysis/reviewer_packets.json)
- [Coverage versus exact-match figure](../results/task_07/analysis/held_out/accuracy_coverage.svg)
- [Paired ablation figure](../results/task_07/analysis/held_out/paired_ablation.svg)
- [Frozen acquisition and analysis checksums](../results/task_07/artifact_manifest.json)

Task 07 is complete for the frozen automated evaluation and the prepared human review package. Task 08 awaits approval.
