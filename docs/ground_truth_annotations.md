# Ground-truth annotation specification

An evaluator pairs a runtime snapshot with one annotation by `snapshot_id`. Use the [annotation JSON schema](schemas/annotation.schema.json) and `sentinelops.evaluation.annotations.Annotation` for validation.

| Field | Meaning |
| --- | --- |
| `split`, `template`, `family` | Evaluation split, opaque curator template ID and family for grouping and analysis |
| `category`, `root_cause`, `severity`, `complexity` | Curator judgment for diagnosis, priority and task structure |
| `relevant_ids` | IDs within the paired runtime snapshot that an evaluator should inspect |
| `supporting_ids` | Signals that support the diagnosis or, in ambiguous cases, establish the available observations and evidence gaps |
| `contradictory_ids` | Counterevidence to a plausible alternative or a reason to qualify a claim |
| `expected_recovery`, `invalid_recovery` | Reference plan actions and representative policy violations |
| `abstain` | Evidence is insufficient to assign a root cause |
| `success_conditions` | Required service-field values after the reference action sequence |

Supporting and contradictory IDs are disjoint and jointly cover the relevant set. A reference plan is empty for abstention and cases where change is unwarranted. The invalid action example in each case probes critical-service isolation. The evaluator should grade alternative plans against postconditions and preservation constraints. Runtime modules only load snapshot bytes and never import or dereference annotations. The verifier checks all evidence references, absence of label fields and answer strings, and reference recovery against simulator results.
