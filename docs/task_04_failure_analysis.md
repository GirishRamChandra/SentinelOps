# Task 04 failure analysis

| Observation in the original traces | Diagnosis | Task 05 response |
| --- | --- | --- |
| All three cases abstained, including two answerable cases | The verifier favored certainty and used terminal abstention even when its prose suggested a resolvable gap. This was observed with Qwen under the original prompt. | Frame verification around an evidenced proximate mechanism, distinguish optional gaps, and provide registered diagnostic descriptions and requirements. |
| Metric analysis lacked a metric argument | The general model schema allowed fields that the downstream tool required. | Validate against the exact tool schema before dispatch and allow bounded field-level correction. |
| Gateway dependency query returned no edges | The 10-minute query excluded topology records captured 50 minutes before the alert. The model failed to find more informative corroboration. | Make available tool semantics and prior results explicit. Preserve empty results as observed outcomes. |
| Original runs stopped before recovery planning | The graph correctly required an independently supported candidate. The preceding abstentions blocked recovery. | Preserve the gate and validate any reached plan outside the model. |
| Pilot accepted an alert as a diagnosis in the insufficient-evidence case | The model cited the generated alert as its candidate mechanism, and the original overlap gate accepted any shared ID. | Require shared substantive support and distinguish provenance checks from causal judgment. |

The historical trace and pilot are retained so changes in behavior can be audited. [Task 04 traces](../reports/investigation_demo_traces.json) · [Task 05 pilot](../reports/task_05_pilot_traces.json)

After the generic-alert gate, an intermediate Task 05 run still treated a reported telemetry gap as causal support. The final gate rejects that citation pattern while allowing an unrelated optional gap. The captured intermediate run shows both the improvement on answerable cases and the remaining failure that motivated the guard. [Intermediate Task 05 traces](../reports/task_05_pre_gap_guard_traces.json)
