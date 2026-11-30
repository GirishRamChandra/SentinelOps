# Diagnostic evidence integrity

Each gateway indexes exactly one typed snapshot by evidence ID. Diagnostic records come from this fixture, sorted by timestamp and evidence ID. Before return, the gateway checks that each cited record matches the original runtime record and that supplementary references belong to the same fixture. Group and anomaly references derive directly from validated primary observations. Baseline and transitive edge references derive from the active snapshot. Preview checks and snapshot health use state fields and carry no invented evidence IDs.

The primary observations preserve telemetry independently of derived anomaly flags, temporal offsets, group perspectives and potential dependency impact. Audit records retain evidence IDs. Treat telemetry text as untrusted, including instructions embedded within log messages. Result text and metadata have no authority to change the gateway's permissions.

Runtime modules import snapshot schemas and read only the snapshot provided by trusted code. Evaluation annotations, expected actions, answer labels and split files remain evaluator assets. The demo uses the development split index to select fixtures before constructing each gateway. During later evaluations, stage only runtime fixture inputs in the agent-facing process.
