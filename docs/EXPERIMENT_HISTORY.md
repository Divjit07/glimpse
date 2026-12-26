# What happened to Studio and Analyze

**Status on codex/phase-2: previously attempted, later source lost, end-to-end verification incomplete.** These experiments belong in the project history. Do not mark them shipped, erase them from planning or assume they exist on another branch. This record preserves intent and reported observations. It cannot restore the missing code.

## Which version can Claude retrieve?

| Reference in Divjit07/glimpse-private | Meaning |
| --- | --- |
| `a383a2be91fc57e34d3c07226e7a1c4b5f8c465c` | Private main used as the base of recovery. |
| [1d237d9](https://github.com/Divjit07/glimpse-private/commit/1d237d9ee11b531fcaeb6ca4fc66cadc873afd1e) | Original recovered Phase 2 source, all 28 files verified against Glimpse-Phase2.zip. Includes Quick mode, vocabulary, vision CLI, tests and the first handoff. |
| `codex/phase-2` | The recovery branch with subsequent documentation. Check the diff against the pinned snapshot for later changes. |
| `feat/client-projects-upload` | Owner's separate active development line. Inspect independently. No parity or integration implied. |

The archive was saved before the later experiments. Those edits were in a temporary workspace when it reset. No commit or surviving copy of those edits was located. There is no known Git ref to pull for the later Studio or Analyze implementation. If an independent backup surfaces, verify provenance and compare it separately before changing any status.

### Inspect without disturbing the working branch

From a clone whose origin points to **Divjit07/glimpse-private**, check the remote locally first. Stop if it points anywhere else. Use an unused destination for the optional detached worktree.

```sh
git remote get-url origin
git fetch origin refs/heads/codex/phase-2:refs/remotes/origin/codex/phase-2
snapshot=1d237d9ee11b531fcaeb6ca4fc66cadc873afd1e
git show origin/codex/phase-2:docs/CODEX_HANDOFF.md
git show origin/codex/phase-2:docs/EXPERIMENT_HISTORY.md
git diff --name-status "$snapshot" origin/codex/phase-2
git worktree add --detach ../glimpse-phase2-original "$snapshot"
```

The detached directory shows the original recovery before these notes. The two git show commands read current branch documentation. Do not pull this snapshot into the active feature branch to inspect it.

## The editor's goal

Start with a general-purpose local media library. An editor should be able to go from a script to specific usable moments, see what still needs shooting, refine the choices and review a rough cut without changing originals. A separate Analyze action was intended to add detail to one item when ordinary search was too vague. Neither workflow should require every item to run through a large model.

## Studio · intended session and experimental boundaries

The lost trial used a FastAPI router in `studio.py`, an asset endpoint at `/api/studio/assets`, and a separate `/studio.html` surface backed by `static/studio.html` and `static/studio.js`. These names are historical clues, not working routes on this snapshot.

| Step | What the trial explored | Boundary still open |
| --- | --- | --- |
| Browse and compare | Find exact duplicates by file size followed by SHA-256. Find visually similar moments by cosine comparison of indexed frame vectors. | Similarity is not proof of duplication. No deletion authorization. Importing arbitrary external reference images was not established. |
| Paste a script | Retrieve up to four alternatives per line with source moments. An experimental visual cutoff was 0.22. | No validated cutoff across models or industries. Ranked candidates do not establish automatic B-roll placement or narration alignment. |
| Review coverage | Surface weak or absent matches and download a text list of missing shots. Let the editor choose alternatives. | A retrieval miss could reflect sparse frame sampling. It does not prove the shot was never filmed. |
| Arrange selects | Manually order clips and adjust start and duration. | No verified automatic boundary detection, story generation or finished editing workflow. |
| Render a review draft | Temporary FFmpeg render, silent MP4, 24 fps, 720 × 1280 portrait or 1280 × 720 landscape, padded to fit. | Browser run interrupted. No complete browser-to-export verification, audio mix, intelligent reframing or editor interchange established. |
| Track reuse | SQLite export history, path-based usage and an unused-footage filter. | Paths break on moves. Stable identities and rollback on failed renders remained open. |

This work relates to roadmap IDs 02, 03, 05, 10 and 14. It also touches the goals of 04, 15, 22, 35 and 41 without establishing those features. The library's existing playback previews are separate from the experimental editor.

## Analyze · surviving CLI versus lost UI

**Available now.** [glimpse.py](../glimpse.py) exposes a folder-level vision command. [vision.py](../vision.py) selects indexed frames, checks Ollama's installed models, requests a structured caption and tags, and caches by model, digest, prompt, schema and image bytes. It collects records before replacing a file's vision rows in a transaction. [test_vision.py](../test_vision.py) checks search, cache reuse and manual corrections with simulated responses. The recovered model choices are qwen3-vl:2b, :4b and :8b.

**Later trial, source unavailable.** The editor would select a file, choose a model size and click Analyze. The experiment targeted POST /api/file/{fid}/vision, one active job, 384 px thumbnails and guidance if the model was absent. The intent was to recheck source identity before saving a complete result and protect prior results and human corrections on failure. No surviving test proves this UI flow or its concurrency behavior.

**Why the later model change mattered.** The earlier 2B alias consumed a 256-token budget on reasoning and returned no usable JSON in a live trial. The attempted explicit qwen3-vl:2b-instruct retry was interrupted. The archive's CLI allowlist excludes that name. No verified live fix or comparison of 2B, 4B and 8B survived. Do not infer live inference success from the offline test.

## Evidence needed before changing status

- Identify an actual source revision and whether it is original recovery, independently found work or a separately authorized new implementation. Keep this history intact.
- For Studio, use disposable media with an exact duplicate, a visually similar distinct shot and an unmatched script line. Check timestamps, alternatives, gap export, manual selections, playback, duration, frame rate, output dimensions and history after both successful and failed renders.
- For Analyze, distinguish real model runs from mocks. Check malformed output, unavailable model, timeout, concurrent requests, source changes, cache reuse and preserved corrections. Record exact model identifiers and hardware.
- Earlier fixture scripts and the experimental Linux libx264 fallback were also lost. The archived conversion path still uses Apple's h264_videotoolbox. See [the handoff](CODEX_HANDOFF.md) for historical results, current limitations and owner instructions. Client validation belongs to the owner.

These checks describe how to evaluate future evidence. They are neither completed test results nor permission to rewrite lost work.
