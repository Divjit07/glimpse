# Glimpse handoff · 2026-12-26

**Start here.** `main` holds the current Mac app and the shared documentation. The next engineering task is to bring the useful parts of `codex/phase-2` into it by hand. The owner will test real client footage personally at a later stage.

## What can I run?

| Source | Evidence | Limits |
| --- | --- | --- |
| `main` | Everything in the original app, plus a library per client, footage and brand-kit uploads, takes (A-roll or B-roll, in and out) with eyes, focus and words checks, Good and Bad marks, Best first, More like this, cleaned speech and full-quality cuts. Thirty core checks passed on a Mac. | The spa label set is used only for a spa client, but the offer label applies to every client. A file that is moved, renamed or changed loses its labels and marks on the next scan. No Studio or vision command. |
| Branch `codex/phase-2` | Quick scan, 113 industry-neutral labels, a rescan that keeps label corrections, a double-click launcher and optional Ollama descriptions. Twelve core checks and one simulated vision test passed. | Built on the original app, so it has no clients or takes. It conflicts with `main` in eight files. Never run with a real vision model. |
| Later Studio and Analyze experiments | Notes only, below and in `docs/EXPERIMENT_HISTORY.md` on `codex/phase-2`. | **Not built.** The code was lost before it was saved. |

The [roadmap](FEATURE_ROADMAP.md) tracks scope. The counts at this handoff are one baseline capability, twelve partial, four prototypes and 28 planned. A prototype label does not imply recoverable source or a completed feature.

## Recover the neutral build

1. The saved archive is unpacked on `codex/phase-2` (commit 1d237d9). Check it out separately. Never overwrite a working library.
2. Compare code and lockfiles against the baseline. Review the 113 neutral prompts in vocabulary.json, separate data-general directory, confidence gates, Quick mode, staged reindex, manual edits, vision.py and CLI/search integration. Exclude databases and media. If no archive is available, implement these behaviors from the guides with regression tests.
3. Run [evaluation](EVALUATION.md) in a disposable checkout. Validate corrections through a model change and simulated interruption before moving a library. Keep a local checkpoint after each verified change.
4. Continue with the [delivery queue](IMPLEMENTATION_PLAN.md). Record the actual revision, tests and outstanding risks here.

## Reconstruction notes for lost work

- **Analyze.** The original Qwen3-VL 2B alias spent a 256-token budget on reasoning and returned empty output during a trial. Retry with an explicit Instruct variant, starting with qwen3-vl:2b-instruct. The experiment used 384 px thumbnails, 2B/4B/8B selection, one active job and POST /api/file/{fid}/vision. Recheck the source before committing the complete result. Show setup guidance for a missing model. The live retry was unfinished.
- **Studio.** A FastAPI router in studio.py served /api/studio/assets with a separate /studio.html and studio.js. Rebuild exact duplicates by size then SHA-256, similar frames by cosine score, four candidates per script line, editable selections and a downloadable gap list. The trial cutoff of 0.22 needs calibration per model.
- **Rendering.** Trial output was a silent 24 fps MP4, 720 × 1280 or landscape, padded to fit. Users controlled order, start and duration. Rebuild temporary rendering and SQLite export history, including an unused filter. Replace fragile path-based usage with stable asset IDs. Use libx264 when VideoToolbox is unavailable. Verify playback, output duration, failed jobs and usage rollback. The browser run was interrupted.
