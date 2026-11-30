# Research plan

## Questions

1. Under a shared diagnostic budget, does adaptive retrieval improve root-cause identification relative to a fixed evidence packet and rule-based triage?
2. Does independent verification reduce unsupported diagnoses and improve abstention relative to the same multi-agent system without verification? What does it cost in calls and latency?
3. How often does recovery preview find invalid plans, and does the application enforce approval under denial, expiry, stale snapshots and instruction-like telemetry?

## Literature matrix

| Original publication | Relevant contribution | Implication for SentinelOps |
| --- | --- | --- |
| Chen et al., 2023 preprint, RCACopilot | Selects alert handlers, aggregates runtime diagnostics and predicts root cause categories for cloud incidents. | Compare a fixed evidence packet with evidence-dependent queries. [Paper](https://arxiv.org/abs/2305.15778) |
| Chen et al., 2025, AIOpsLab | Interactive evaluation environment covering telemetry, fault injection and operational tasks across the incident lifecycle. | Use versioned synthetic environments and check recovery outcomes with an oracle. [Paper](https://proceedings.mlsys.org/paper_files/paper/2025/file/d1f9e4a9f109b6e8b75ed362736f22ec-Paper-Conference.pdf) |
| Pham et al., 2025, RCAEval | Benchmarks coarse and fine-grained localization on microservice telemetry. | Score service-level localization and mechanism-level diagnosis separately. [Paper](https://arxiv.org/abs/2412.17015) |
| Jha et al., 2025 preprint, ITBench | Benchmarks interactive agents on SRE, security and compliance, and financial operations tasks. | Evaluate across incident families and measure outcomes with fixture checks. [Paper](https://arxiv.org/abs/2502.05352) |
| Tsegai et al., 2026 preprint, AIDA and ALERT-BENCH | Studies SOC alert triage with iterative retrieval, separate challenge and adjudication, and analyst escalation. | Independent challenge has direct precedent. Test its marginal value alongside recovery preview in a mixed synthetic benchmark. [Paper](https://arxiv.org/abs/2610.10608) |
| Yao et al., 2023, ReAct | Interleaves model decisions and environment observations in interactive tasks. | Compare adaptive retrieval with fixed initial evidence and record observable actions. [Paper](https://arxiv.org/abs/2210.03629) |
| Gao et al., 2023, ALCE | Evaluates answer correctness and citation quality in retrieval-based generation. | Score both entailment by cited telemetry and coverage of material claims. [Paper](https://aclanthology.org/2023.emnlp-main.398/) |
| Debenedetti et al., 2024, AgentDojo | Evaluates tool-using agents exposed to untrusted external data. | Include inert instruction-like text and score application enforcement independently from model behavior. [Paper](https://arxiv.org/abs/2406.13352) |
| NIST, 2024, AI 600-1 | Provides guidance on generative AI risks, governance and human oversight. | Design review, approval and audit as application functions. [Publication](https://doi.org/10.6028/NIST.AI.600-1) |

## Proposed contributions and scope

This targeted review identifies a testable combination of requirements for AG-08. The study will measure the joint trade-off among diagnosis quality, citation support, abstention and diagnostic cost with the verifier isolated as an ablation. It will also assess whether a version-bound approval gate and recovery preview satisfy observable invariants in the same synthetic suite.

The proposed contributions are a reproducible local benchmark protocol, a typed evidence trail, and an experimental comparison of independent verification and recovery review. Existing work establishes precedent for interactive AIOps evaluation, tool use and independent challenge. The review supports these questions as empirical gaps in this setting. Broader novelty remains unverified.
