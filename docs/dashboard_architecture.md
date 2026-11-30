# Dashboard architecture

Streamlit renders one of eight pages using a shared sidebar for mode and scenario. Plotly presents the fixture topology, live fixture observations and frozen experiment metrics. The UI exposes structured agent decisions and model metadata. It never requests private model reasoning.

```mermaid
flowchart LR
    User[Local Streamlit browser session] --> UI[Dashboard pages]
    UI --> W[Session workspace]
    W --> G[Existing investigation graph]
    G --> O[Local Ollama]
    G --> T[Scoped diagnostic tools]
    G --> DB[(Per-run SQLite)]
    G --> A[Recovery approval gateway]
    A --> DB
    UI --> A
    UI --> R[Captured development reports]
    UI --> F[Frozen aggregate experiment artifacts]
```

A background thread runs each investigation so the Streamlit fragment can poll the associated read-only audit connection. The run's path and approval binding are created server-side. Workspaces live in Streamlit session state with a private temporary directory. The UI uses the safety service for preview handoff, operator decisions and continuation. Each decision targets the pending canonical binding selected within the same browser session.

The replay adapter checks that the captured investigation matches the selected development fixture. A captured recovery attaches only when its run ID matches. The analytics adapter opens only named aggregate metrics, paired-statistic and failure-category artifacts. Evaluation annotations and unblinding keys stay outside dashboard inputs. The System Information verifier hashes frozen files and reports discrepancies without writing to them.

The dashboard is an integration layer. Task 07 acquisition code, experiment outputs and evaluation configuration remain unchanged.
