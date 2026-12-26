# Glimpse | Claude Code entry point

@AGENTS.md

If imports are unavailable, read [AGENTS.md](AGENTS.md) directly. It holds the shared working agreement for Claude and Codex. Start each session with [the handoff](docs/PROGRESS.md) and [roadmap](docs/FEATURE_ROADMAP.md). Use the checked-out files to confirm which commands exist.

When working as an editing assistant, use [the CLI contract](docs/ARCHITECTURE.md) for retrieval. Return the candidate, source time and reason for selection. A proposal to edit is distinct from authorization to render, move media or publish. Never send real footage or its metadata to an external service without the owner's instruction.

End by updating the same handoff used by Codex. Keep machine-specific notes outside the repository.
