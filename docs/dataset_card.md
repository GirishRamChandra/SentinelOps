# SentinelOps synthetic incident dataset v1

This dataset supports local research on evidence retrieval, diagnosis, abstention and simulated recovery. All identities, infrastructure, observations and changes are fictional. There are 36 scenarios, split into 24 development and 12 held-out cases.

## Construction

The curator catalog contains six families covering deployment, resource pressure, dependencies, identity, policy and ambiguity. Each family has six independently narrated cases with four assigned to development and two to holdout. Monitoring edge variants are grouped within a single split. Seed 20261129 controls opaque IDs, encounter times and background metric variation. Each frozen case combines a synthetic alert, topology and service state with ordered telemetry. Hand-authored signals, corroborating observations and counterevidence supplement the generated background. All incident telemetry precedes or coincides with the alert.

- `data/runtime/` contains one typed snapshot per case. [Snapshot JSON schema](schemas/snapshot.schema.json)
- `data/evaluator/` contains labels and split membership. [Annotation JSON schema](schemas/annotation.schema.json)
- `data/manifest.json` contains SHA-256 checksums for both views and the split lists.

From the project root, verify the frozen bytes and deterministic regeneration with `uv run --locked python scripts/generate_dataset.py --verify`. Generate a separate copy with `uv run --locked python scripts/generate_dataset.py --output /tmp/sentinelops-dataset`. Freeze changes as a new dataset version after curator review.

## Intended interpretation

The 36 hand-authored cases provide controlled coverage. Counts reflect design choices. Repeated phrases, metric ranges and topology variants may be learnable shortcuts. The holdout includes related incident families and supports a narrow distribution-shift test rather than a generalization claim about unrelated systems. The 12-case holdout is small, has no benign-labeled case and contains proportionally more multi-stage cases. Monitor topology variants are deliberately split-disjoint and can act as split fingerprints. Recovery state abstracts business invariants to explicit flags. Treat all results as synthetic evidence about this benchmark design.

Keep the curator catalog, evaluator labels, split lists, aggregate reports and generator outside agent inputs and retrieval indexes. Use a runtime-only mount when benchmarking. Repository readers can inspect both views, so holdout integrity also depends on evaluation procedure and access discipline.
