# Glimpse handoff · 2026-12-26

**Start here.** Git contains the original Mac app and shared documentation. The next engineering task is to reconcile the saved Phase 2 prototype with the current checkout in a private working copy. Keep app changes local. The owner will test real client footage personally at a later stage.

## What can I run?

| Source | Evidence | Limits |
| --- | --- | --- |
| Git application baseline at a383a2b | Local indexing, visual and transcript search, playback, tags, faces, browser and CLI. Nine core checks passed in a clean copy. | Legacy industry prompts and promotional rules remain. No Studio or optional vision command in this revision. |
| Separate Glimpse-Phase2.zip | Recovered and checked separately. Twelve core checks and one simulated vision test passed. | Outside Git. A fresh clone will not contain this code. No verified live Instruct inference. |
| Later Studio and Analyze experiments | Design and experimental results recorded below. | Uncommitted workspace changes were lost on reset. Look for a newer owner copy before rebuilding. |

The [roadmap](FEATURE_ROADMAP.md) tracks scope. The counts at this handoff are one baseline capability, seven partial, five prototypes and 32 planned. A prototype label does not imply recoverable source or a completed feature.

## Recover the neutral build

1. Check local branches, untracked files and any newer source before merging. The saved archive has SHA-256 `99c2ac0928d228255c09486873af3bda5626c0ae29c31c690013ea8fb699abac`. Obtain it from the owner if absent. Extract separately. Never overwrite a working library.
2. Compare code and lockfiles against the baseline. Review the 113 neutral prompts in vocabulary.json, separate data-general directory, confidence gates, Quick mode, staged reindex, manual edits, vision.py and CLI/search integration. Exclude databases and media. If no archive is available, implement these behaviors from the guides with regression tests.
3. Run [evaluation](EVALUATION.md) in a disposable checkout. Validate corrections through a model change and simulated interruption before moving a library. Keep a local checkpoint after each verified change.
4. Continue with the [delivery queue](IMPLEMENTATION_PLAN.md). Record the actual revision, tests and outstanding risks here.

## Reconstruction notes for lost work

- **Analyze.** The original Qwen3-VL 2B alias spent a 256-token budget on reasoning and returned empty output during a trial. Retry with an explicit Instruct variant, starting with qwen3-vl:2b-instruct. The experiment used 384 px thumbnails, 2B/4B/8B selection, one active job and POST /api/file/{fid}/vision. Recheck the source before committing the complete result. Show setup guidance for a missing model. The live retry was unfinished.
- **Studio.** A FastAPI router in studio.py served /api/studio/assets with a separate /studio.html and studio.js. Rebuild exact duplicates by size then SHA-256, similar frames by cosine score, four candidates per script line, editable selections and a downloadable gap list. The trial cutoff of 0.22 needs calibration per model.
- **Rendering.** Trial output was a silent 24 fps MP4, 720 × 1280 or landscape, padded to fit. Users controlled order, start and duration. Rebuild temporary rendering and SQLite export history, including an unused filter. Replace fragile path-based usage with stable asset IDs. Use libx264 when VideoToolbox is unavailable. Verify playback, output duration, failed jobs and usage rollback. The browser run was interrupted.
