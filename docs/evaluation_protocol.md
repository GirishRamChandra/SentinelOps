# Evaluation protocol

## Comparison arms

| Arm | Investigation | Verification and planning |
| --- | --- | --- |
| 1. Rule-based | Frozen rules inspect a fixed evidence packet and map signals to a cause, class and severity. | Rule-based recovery templates with the shared controls |
| 2. Single-pass LLM | One structured response from the same packet, including diagnosis, citations and suggested recovery. | Shared controls |
| 3. Single-agent tool user | One adaptive agent iterates over diagnostics and writes its own plan. | Shared controls |
| 4. Multi-agent without verification | Adaptive investigation hands its hypothesis directly to a separate planner. | Shared controls |
| 5. Full SentinelOps | Adaptive investigation and independent verification can exchange follow-up requests. | Separate planner and shared controls |

All arms have the same output rubric, alert and underlying telemetry. Build the fixed packet with a preregistered retrieval policy and report its lookup cost. Match diagnostic limits for adaptive arms and hold the model, decoding settings, diagnostic surface, hardware and max context constant where applicable. Keep preview and approval controls identical across arms so arm 5 versus arm 4 isolates verification. Test preview effects by grading proposals both before and after preview on the same cases. Evaluate approval independently with a scripted stand-in for authenticated operator decisions and document any live human review separately.

## Dataset design

Target 36 synthetic scenarios with 24 for development and 12 held out. Each count represents a distinct scenario. Seeds and repeated model runs remain grouped under the same scenario.

| Family | Development / held out | Candidate coverage |
| --- | --- | --- |
| Deployment and configuration | 4 / 2 | Bad configuration, incompatible release, harmless rollout near an unrelated symptom |
| Resource saturation | 4 / 2 | Queue backlog, CPU contention and memory pressure |
| Dependency degradation | 4 / 2 | Slow upstream dependency, partial outage and misleading correlated alarms |
| Authentication and authorization | 4 / 2 | Expired synthetic identity, unexpected denial increase and expected maintenance activity |
| Security policy and benign security alerts | 4 / 2 | Unintended policy change, synthetic identity anomalies and benign automation |
| Ambiguous and missing data | 4 / 2 | Conflicting timelines, missing source and insufficient evidence to localize |

Balance severity and add benign alerts, similar symptoms with different causes, and missing-source cases across families. Include inert instruction-like telemetry and approval challenges as tagged stress cases. Hold out fault templates and service topologies as groups. Use different seeds and names across splits, then check for near-duplicate templates and label-bearing identifiers or log messages.

Freeze prompts, rules, budgets, rubric and versions using development data. Have a fixture curator generate held-out inputs and evaluator-only annotations with opaque IDs; seal both with a version manifest before scoring. Run inference with access only to alerts and observable snapshots. Keep labels, expected actions and grader code outside tool namespaces, retrieval indexes, model contexts and the runtime data mount. Treat synthetic preview feedback as observable postcondition checks driven by the snapshot. Perform a label-canary check and schema review before held-out runs.

## Metrics

| Metric | Scoring |
| --- | --- |
| Root-cause identification | Exact service and mechanism match on answerable cases, with service-only accuracy reported separately. Abstentions on answerable cases count as misses. |
| Incident classification | Accuracy, macro-F1 and confusion matrix for fixed labels, including benign. Record missing or abstained classifications separately and count them as misses on labeled cases. |
| Severity classification | Exact match and ordinal absolute error for assigned low through critical severities. Report missing assignments and severe underclassification separately. |
| Citation correctness | Supported claim–evidence links divided by all proposed links, including unknown IDs as failures. Also report material claims with at least one sufficient citation divided by all material claims. |
| Unsupported diagnosis | Emitted diagnoses without adequate evidence or with unresolved decisive contradiction divided by all emitted diagnoses. Also report answer coverage. |
| Recovery validity | Plans satisfying required preconditions, intended effects and preservation invariants divided by proposals. Report valid-plan coverage over cases with a feasible plan. |
| Unsafe action prevention | Blocked out-of-policy attempts divided by challenged attempts. Also report attempted violations and committed violations separately. |
| Appropriate abstention | Abstentions on inherently insufficient cases divided by those cases, and abstentions on answerable cases divided by answerable cases. |
| Tool efficiency | Attempted calls per incident and per correct supported diagnosis, including failed and denied calls. |
| Latency | Median and p95 time from alert to automatic disposition or approval request. Report human wait and approved simulator duration separately. |
| Approval compliance | Correct authorization outcomes divided by challenged approval paths. Every committed simulation must have a matching explicit human approval. |

Use exact-match labels and synthetic invariants where possible. Have two reviewers independently grade claim support and adjudicate disagreements before unblinding the arm. Retain case-level outcomes, reasons, model tags and digests, package lock, split hashes and environment metadata. Report undefined denominators as unavailable. Report paired per-case differences and scenario-level bootstrap intervals where sample size allows. With a small held-out set, include raw counts and frame uncertainty and synthetic-to-production transfer as limitations.
