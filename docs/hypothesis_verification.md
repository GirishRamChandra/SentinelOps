# Hypothesis verification

The verifier receives ordered observations, cited candidates and the authorized diagnostic catalog in a fresh model context. The prompt asks for the best evidence-backed proximate mechanism, how it explains the symptom, which alternatives remain plausible and whether counterevidence is material. Evidence packing retains cited records and favors chronology and case observations over routine inventory. The reviewer can support, contradict, request a new diagnostic or abstain when the evidence cannot resolve the mechanism.

```mermaid
flowchart LR
    E[Collected evidence and hypotheses] --> V[Independent model review]
    V --> C{Check citations and shared substantive support}
    C -->|Invalid or context only| A[Abstain]
    C -->|Further investigation| T[Bounded read with argument preflight]
    T --> E
    C -->|Contradicted| E
    C -->|Insufficient evidence| A
    C -->|Supported| P[Recovery planning]
```

The application checks that all IDs belong to the collected evidence ledger. To endorse a candidate, the reviewer must share at least one substantive cited record with it. Generic alerts, routine probes, topology, inventory and cross-check-only overlap cannot establish the mechanism. Supporting citations may not overlap the candidate's recorded counterevidence, and reviewer contradictions may not directly contradict cited candidate support in a supported verdict. A model verdict that fails these checks cannot cause a diagnosis or authorize planning. A passing citation gate establishes scope and minimum grounding. Semantic causal judgment remains fallible.

The model sees registered descriptions and the mandatory metric argument. The application projects relative time windows into fixture time and validates the resulting request against the specific registered tool before dispatch. It sends sanitized field locations back to the same role for one correction attempt by default. This consumes the existing model budget. No tool argument is guessed by the application. Existing read, iteration, repetition and wall-time bounds remain in force.

A targeted data-quality guard rejects a supported verdict when the candidate and reviewer both cite an explicit statement of missing telemetry as positive causal support. This uses observable text about unavailable audit data, logs, metrics or related records. Uncited gaps do not block a supported diagnosis. The lexical guard catches a known failure mode and cannot identify every way a model might confuse a symptom or data gap with a cause.
