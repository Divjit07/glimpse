# Decision log

Each entry records the reason, consequence and condition for reconsideration. These decisions guide future work. Check [progress](PROGRESS.md) for implementation status.

| ID | Direction | Why and when to revisit |
| --- | --- | --- |
| D01 | Start with an empty, industry-neutral library. | Fixed client labels create irrelevant results. Let owners add opt-in packs and test for leakage across libraries. |
| D02 | Process locally on Mac first. | Editors can work offline after setup and keep originals on their drives. Consider remote inference only with explicit opt-in, cost controls and a clear data boundary. |
| D03 | Preserve originals and store human edits separately from predictions. | Models and taxonomies change. Reindexing must be reversible and retain corrections. Block migration if a round trip loses any edit. |
| D04 | Use fast indexing first and richer analysis on demand. | Running every model on every frame is expensive. Change defaults only after measuring latency, quality and memory on target hardware. |
| D05 | Improve retrieval from corrections before training. | Preferences need immediate, reversible effects. Assess fine-tuning only with permissioned examples and held-out evidence of systematic failure. |
| D06 | Keep retrieval accessible through one core and several interfaces. | The UI, CLI and future assistant tools should agree on IDs and timestamps. Introduce a separate service only when deployment requires it. |
| D07 | Keep editors in control of output. | Suggestions can be wrong. Preview choices, show gaps, make export explicit and log usage only after successful output. |
| D08 | Defer hosted storage and subscriptions until the local workflow is reliable. | Evaluate optional sync, self-hosting and managed compute separately. Require isolation, deletion, recovery and measured unit costs before a paid pilot. |

For a change, append a dated entry identifying the superseded ID, supporting evidence and any migration or rollback steps. Keep unvalidated model and pricing choices provisional.
