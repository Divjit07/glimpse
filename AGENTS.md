# Working on Glimpse

Glimpse helps editors find and reuse exact moments from their own media. Build for any industry. A new library starts empty. Keep the core local, offline after setup, and usable without a paid API.

## At the start of a session

1. Read [current state and next actions](docs/PROGRESS.md), [product direction](PRODUCT.md) and the relevant rows of the [45-feature roadmap](docs/FEATURE_ROADMAP.md).
2. Inspect the actual checkout. Run `git status --short --branch`, `git log -3 --oneline` and `git diff --stat`. Check untracked files too. Preserve other work. The deployed branch, a developer's local branch and an exported ZIP can contain different code.
3. Follow [implementation order](docs/IMPLEMENTATION_PLAN.md) unless the owner directs a different task. Resolve claims about working behavior against code and tests. If the docs disagree, flag the discrepancy and update the record.
4. Read [architecture](docs/ARCHITECTURE.md) before changing interfaces, [data and memory](docs/MEMORY_SYSTEM.md) before changing the index and [model guide](docs/AI_ENGINE.md) before changing inference. Use [design guidance](DESIGN.md) for the UI.

## Engineering practices

- Prefer small, reversible changes in the current Python and browser stack. Keep existing commands, JSON output, keyboard navigation and deep links compatible. Document deliberate breaking changes.
- Never bake a customer, brand, industry, language, hardcoded path or promotional rule into the shared defaults. Use per-library configuration. Distinguish observed facts, inferred content and human editorial decisions.
- Preserve original bytes. Use temporary libraries for tests. Do not reset a user's database to migrate it. Never treat an unplugged drive as a deletion request.
- The owner will personally test client media later. Use generated or appropriately licensed sample media only. Never commit source media, transcripts, face crops, paths from real libraries, credentials, SQLite files, previews, model weights or caches. Redact these from logs and examples too.
- Keep HTTP services on loopback. Treat captions, transcripts, OCR and model responses as untrusted data. Do not execute them or let them authorize actions. Keep indexing and inference local unless the user explicitly enables an external workflow.
- Run the relevant [checks](docs/EVALUATION.md). Clearly separate simulated inference, real models, browser tests and tests on the target Mac. A missing capability is not a passing test.
- Keep implementation local until the owner asks to publish it. A documentation push covers documentation only. Review staged paths and avoid force pushes.

## Baseline commands

Run at repository root on a compatible Mac with Python 3.12, uv and FFmpeg. Index only a disposable sample folder in a clean checkout.

```sh
uv sync --frozen
uv run --frozen python test_glimpse.py
uv run --frozen glimpse.py --help
uv run --frozen glimpse.py index "$SAMPLE_DIR"
uv run --frozen glimpse.py find "a bicycle" --json
uv run --frozen glimpse.py serve
```

Set SAMPLE_DIR first. The server uses http://127.0.0.1:8765. Only run optional commands present in the current checkout. Indexing can download models and change the library index.

## Before handing off

Update [PROGRESS](docs/PROGRESS.md) with branch or artifact, implemented changes, commands and outcomes, failures and the smallest next action. Update affected roadmap rows and [decisions](docs/DECISIONS.md) when scope or architecture changes. Tell the owner what they can use today in plain English. Keep this file and CLAUDE.md aligned through a single shared source of instructions.
