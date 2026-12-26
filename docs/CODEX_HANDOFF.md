# Glimpse Phase 2 recovery

**Read next:** [Studio, Analyze and vision experiment history](EXPERIMENT_HISTORY.md). It records the intended workflows, what was attempted, what survives and how to inspect the original snapshot independently.

## Scope and provenance

Use **Divjit07/glimpse-private** only. The owner's active work is on `feat/client-projects-upload` (observed at `3eaa8ffd0508a447ec1da557bf5a6700c513972c`). This recovery is isolated on `codex/phase-2`, directly from private `main` at `a383a2be91fc57e34d3c07226e7a1c4b5f8c465c`. No merge or feature-branch code was requested. The branch is an older snapshot and may lack substantial newer functionality. Do not replace the owner's working tree with it.

All 28 files of Glimpse-Phase2.zip are at repository root with their original relative paths, without the enclosing directory. Archive SHA-256 is `99c2ac0928d228255c09486873af3bda5626c0ae29c31c690013ea8fb699abac`. Identical assets come from the base commit. Keep the three base-only .claude and .impeccable files untouched. The original recovery added this handoff. A later documentation-only update added CLAUDE.md and the experiment history. No missing code has been reconstructed.

## Recovered behavior

- Start-Glimpse.command offers Open library, Quick scan and AI scan on macOS. Quick mode indexes metadata and previews without loading inference models. The CLI exposes index, serve, find, labels and vision. See [README](../README.md) for setup.
- The default index lives in data-general/. A new library uses 113 descriptions in vocabulary.json across subject, scene, action and composition. Weak evidence can leave categories empty. User edits and learned prompts are local. Quick-to-AI upgrade and failed scan behavior have regression tests.
- The optional vision.py CLI calls local Ollama for sampled frames, caches results in SQLite, and makes descriptions searchable. Example after indexing a disposable sample directory with the model installed, `uv run --frozen glimpse.py vision "$SAMPLE_DIR" --samples 1`. The archived CLI restricts model names to the aliases listed below.

## Exact recovery tests

Fresh extraction, Linux, Python 3.12.16, no client media. Run from the project root. Both scripts use test doubles for inference. No model weights are required for these checks.

`python -B test_glimpse.py` exited 0. All 12 checks passed.

```text
ok  test_cluster_groups_people_and_keeps_existing_ones
ok  test_frame_times_stay_inside_the_clip
ok  test_search_ranking
ok  test_vectors_are_redone_when_the_search_model_changes
ok  test_english_translation_is_added_and_searchable
ok  test_tags_are_auto_made_editable_and_searchable
ok  test_labels_rename_merge_delete_everywhere_and_new_ai_labels
ok  test_specs_are_the_files_own_upright_and_readable
ok  test_face_models_download_once_and_never_half
ok  test_quick_scan_upgrade_preserves_choices_and_failed_scan_keeps_preview
ok  test_low_evidence_action_abstains
ok  test_library_isolation_and_categories
```

`python -B test_vision.py` exited 0. One offline integration test passed on a generated image with a simulated Ollama response.

```text
[1/1] example.jpg
         done in 0.0s
Indexed 1 new or changed files. 1 files in the library.
example.jpg: 1 frames
Vision: 1 generated, 0 cached, 0 files failed
example.jpg: 1 frames
Vision: 0 generated, 1 cached, 0 files failed
OK: vision indexing, search, reuse and manual corrections
```

`bash -n Start-Glimpse.command` exited 0 (syntax only). `python -B glimpse.py --help` displayed all five commands. No GUI, live inference, Mac acceleration or customer acceptance run in this recovery.

## Earlier evidence and models

Historical results are taken from the earlier project record. The original run logs and fixture generator are unavailable. Do not report these as a benchmark for this commit.

| Model or runtime | Observed result and limit |
| --- | --- |
| MobileCLIP2-S2 / dfndr2b through OpenCLIP | Earlier real visual search smoke test located the cat, coffee and astronaut at 1, 7 and 11 seconds in a 12-second video with four-second scenes. Frame sampling can miss short events. Action labels infer from still images. |
| faster-whisper, configured as deepdml/faster-whisper-large-v3-turbo-ct2 | Earlier real speech search found the synthetic yellow bicycle example. No measured word error rate or multilingual accuracy. |
| Ollama qwen3-vl:2b | The earlier alias resolved to a reasoning variant. A 256-token generation budget yielded empty content instead of usable JSON. The archived request includes think=false and num_predict=256. No confirmed live fix. |
| qwen3-vl:2b-instruct | An experimental retry was interrupted before verification. The recovered allowlist does not accept this name. |
| qwen3-vl:4b and qwen3-vl:8b | Selectable in the archived CLI. No preserved successful live run for either size or their Instruct variants. |
| Helsinki-NLP Opus-MT language-to-English and mul-en fallback | Wired for translation. Search handling tested with simulated translation. No verified live translation accuracy. |
| OpenCV YuNet and SFace | Wired for face detection and recognition. Download behavior and grouping tested with substitutes. No preserved live quality measurement. |

The earlier sample run reported 15 valid assets indexed, one invalid file skipped and 10/10 expected first results across cat, coffee, rocket, man with camera, galaxies, astronaut, printed text, motorcycle, grass and yellow bicycle. The nine original core checks also passed on the earlier baseline. No general accuracy claim follows. Alternative tools discussed for retrieval, audio, tracking, mobile inference and training were ideas. No fine-tuned checkpoint or training run is evidenced.

## Missing and unfinished

The workspace reset lost later uncommitted files. The saved archive, available local copies and project history do not supply recoverable versions of the following experiments. These descriptions are for identification only.

- Studio router (studio.py), static/studio.html and static/studio.js, including the asset browser, exact duplicates, similar frames, script alternatives, missing-shot list, manual ordering and trim choices, silent draft rendering, usage history and unused filter. The earlier browser run was interrupted. Path-based usage was fragile. No verified end-to-end export remains.
- Analyze button, per-file vision route, single-job guard, model selector, smaller thumbnail experiment and later Instruct changes. The original vision CLI and its simulated test survive.
- Earlier sample fixture generator and experimental Linux libx264 fallback. The archive still invokes h264_videotoolbox for conversions, which can fail outside supported Macs. A previous fallback trial succeeded separately.
- No evidence that all 45 roadmap features are complete. Stable identity across moves, comprehensive migration safety, live model validation and cross-project quality remain open for this snapshot. Check the separate active branch before assuming gaps there.

## Owner instructions and product preferences

1. Never push to the public Glimpse repository again. The prior public documentation approval does not carry forward. Keep this recovery separate. Leave main and feat/client-projects-upload unchanged. No merge. Preserve exact surviving source. Report losses without inventing replacements.
2. Build locally on the Mac first. Keep implementation local unless explicitly authorized to publish, as for this recovery branch. Keep media, databases, transcripts, model files, credentials and generated library data out of Git. Do not reuse one customer's media, labels or marketing assumptions as defaults.
3. Support any niche, from an empty library. Find and reuse exact moments in raw footage, photos and reels. Preserve originals. Keep model predictions separate from persistent human additions and rejections through reindexing. Editorial roles such as A-roll and B-roll depend on context.
4. The assistant should obtain safe sample data, test each feature itself and show results. Distinguish prototypes, actual implementations and verified behavior. Finish building before client trials. The owner will personally test real client footage later. Do not access it for this work.
5. Keep shared Markdown context for Claude and Codex covering the 45-feature vision, sequencing, decisions, current status, failures and next steps. Explain technical concepts in plain English. Record what was measured and avoid speculative accuracy claims. The previously published roadmap is separate from this archive.
6. Explore downloadable local models, optional learning from corrections, later fine-tuning, phone access and SaaS hosting. These were questions and future directions. No provider, paid service, hardware purchase, training job or upload of customer material was approved. Compare measured costs and quality first.

Next safe step is a read-only comparison against the owner's current branch and a real local vision test with generated samples when requested. Obtain a surviving backup before attempting recovery of any lost work.
