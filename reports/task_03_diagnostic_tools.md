# SentinelOps — Task 03 diagnostic tools

29 November 2026 · AG-08 — Security Incident Triage Assistant

## Implemented

The scenario-bound gateway exposes typed log search, metric analysis, deployment history, service dependency inspection, security event correlation and recovery simulation. All six are read-only from the agent's perspective. The registry binds capabilities to trusted roles and applies the scenario, input, pagination and call-budget checks before dispatch. LangChain adapters expose the same schemas and route invocations through the gateway. The recovery path calculates effects on a disposable snapshot. [Tool API](../docs/diagnostic_tools.md) · [Registry, permission matrix and Mermaid diagram](../docs/tool_registry.md)

The gateway checks that every returned primary record matches the active fixture and validates supplementary evidence references before return. Results expose observable telemetry and derived signals. SQLite captures invocation ID, role-bound agent identity, scenario, sanitized arguments, result evidence IDs, elapsed time, status and permission decision. Free-text log queries and subjects are represented by lengths in the audit. [Evidence integrity](../docs/evidence_integrity.md) · [Audit specification](../docs/tool_call_logging.md)

## Demonstration and verification

The development-only demo saved ten examples including a two-record log page, a CPU anomaly with two baseline samples, deployment timing, dependency health and impact, grouped security observations, a partial recovery preview, rejected invalid arguments, cross-scenario and role denials, and instruction-like log content. The overlay exists in memory only. [Structured demonstration output](diagnostic_demo_outputs.json)

All 34 tests passed. The suite covers typed LangChain invocation, filtering and pagination, anomaly thresholds, topology and security groups, unauthorized input and capability attempts, forged evidence rejection, non-mutating partial and failed previews, SQLite audit persistence and redaction, and treatment of instruction-like text as telemetry. Ruff lint and format checks, locked sync with dashboard extras, uv lock freshness and dependency compatibility passed. All 74 frozen files matched their SHA-256 digests and deterministic regeneration. The manifest SHA-256 remains `e0c30bd73f5c622d04a97c107a14fbf8545a163462a4d42de8c7102cba3618f2`.

## Files

- Added `tools/diagnostic_models.py`, `tools/diagnostics.py`, `tools/registry.py` and `observability/tool_audit.py` under `src/sentinelops/`.
- Extended the fixture schema to accept future request-volume records and exposed typed disposable preview outcomes in the simulator. Updated its JSON Schema. The frozen corpus remained byte-identical.
- Added `scripts/demo_diagnostics.py`, `tests/test_diagnostic_tools.py`, `reports/diagnostic_demo_outputs.json` and the linked technical documentation.
- Updated `PROJECT_CONTEXT.md`, `README.md`, `pyproject.toml` and `uv.lock`. LangChain Core was promoted from a transitive dependency to a direct dependency at the existing locked version.

## Limits and readiness

The frozen data has no log-level severity or request-volume series. These queries identify missing data explicitly. The metric baseline is a local descriptive reference, and security groups use visible record codes as cues for review. The gateway is ready for Task 04 integration. The agent graph, human approval enforcement and model evaluation remain future work.
