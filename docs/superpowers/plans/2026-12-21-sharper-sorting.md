# Sharper Sorting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each take gets eyes / focus / clear scores and a verdict (Ready, Picture only, Not usable). The library gains Best first, More like this, and thumbs that set the bars.

**Architecture:**
- A Swift helper (Apple Vision) reads faces at 1 fps into a `looks` table.
- `checks.py` turns looks, transcript confidence and voice-over-noise into per-take scores and verdicts.
- `takes.search` and `cut_good` use the verdicts.
- The app shows them and posts the user's marks.

**Tech Stack:** Python 3.12, SQLite, FastAPI, vanilla JS, Swift (Vision), ffmpeg, parakeet-mlx.

**Spec:** `docs/superpowers/specs/2026-12-21-sharper-sorting-design.md`

## Global Constraints
- Local only. Nothing new installed. Client footage is never committed.
- Tests are plain functions in `test_glimpse.py`: `uv run python test_glimpse.py`. No AI models in tests; Vision is tested by hand on Acme Spa.
- A face counts as on camera when all three hold:
  - |yaw − expected(cx)| ≤ 25°, where expected(cx) = −atan((cx − 0.5) · 2 · tan 30°);
  - pitch ≤ 18°;
  - if pupils are found: dy ≤ 0.07 and |dx| ≤ 0.2.
- A face is soft when its sharpness is under 0.5 × the file's median face sharpness, or under 0.5 × the sharpest face in the frame. Faces under 6% of the frame width are ignored.
- clear = mean word confidence × clip((voice-over-noise dB − 6) / 14, 0, 1). The noise term is p90 − p10 of 0.1 s levels in the take, ignoring digital silence under −90 dB.
- Starting bars: eyes 0.7, focus 0.7, clear 0.7.

## Review Focus
1. A take whose file has no looks yet must not count as eyes-off. Scores stay None, and the verdict doesn't penalise it.
2. B-roll: only focus matters. Eyes and sound never veto it.
3. The user's mark always wins, including over a reviewer's exclusion.
4. ffmpeg hanging on a corrupted file: the time limit kills it and the job moves on.
5. More like this on a take with no frames returns nothing rather than erroring.

---

### Task 1: Schema, sound-only vetoes lifted, ffmpeg time limit
**Files:** `store.py`, `takes.py`, `media.py`, `test_glimpse.py`
- `segments.conf REAL`.
- `takes.eyes, focus, clear REAL; heard INTEGER; mark INTEGER; why TEXT`.
- `looks(file_id, t, faces TEXT, PRIMARY KEY(file_id, t))`.
- When `heard` is first added, rows vetoed only for sound (`usable=0` and notes LIKE '%picture works%', or notes in the two sound notes) become `usable=NULL, heard=0`.
- `takes._insert`: faint or dropout sound → `heard=0` and the note, and `usable` stays None.
- `load_log` exclusions whose reason says "picture works" → `heard=0`, not usable=0.
- `media.cut_take(..., timeout)`: `subprocess.run(timeout=max(120, 20 × length))`. `cut_good` also catches `TimeoutExpired`.
- Tests:
  - update `test_takes_with_dropouts_or_faint_sound_are_sorted_out` (heard=0, usable None);
  - new `test_old_sound_only_vetoes_are_lifted`.

### Task 2: Face looks (Swift helper + sampling)
**Files:** `faces.swift`, `checks.py`, `indexer.py`, `test_glimpse.py`
- `checks.helper()` compiles `models/faces` when it's missing or older than `faces.swift`.
- `read_faces(paths)` gives a list of face lists.
- `look_file(db, data, fid, path)`: ffmpeg at 1 fps, ≤1080 wide, with a time limit, then the helper, then a `sharp` value per face, then `looks` rows. A second with no faces gets a row with `[]`.
- `look_missing(db, data, log)`.
- Pure helpers: `on_camera(face)` and `soft(face, frame_faces, median)`.
- Test `test_eye_contact_rule` uses the Acme Spa readings measured on 2026-12-21:
  - Speaker C reading the card (dy 0.17), Speaker A turned (yaw 52 at cx 0.22) and Speaker C looking down at her mic (pitch 21) are off;
  - Speaker A at cx 0.22 with yaw 20 and Speaker B at cx 0.43 with yaw −4 are on.

### Task 3: Scores, verdicts, bars
**Files:** `checks.py`, `ai.py`, `indexer.py`, `test_glimpse.py`
- `ai.transcribe` returns `(start, stop, text, conf)`, and `indexer.transcribe` stores conf.
- `speech_missing(db, data, log)` backfills conf from `voice.flac`, matching by start time (within 0.05 s).
- `score_takes(db, data)` fills eyes, focus and clear.
- `bars(db)` returns `{eyes, focus, clear}`, fit from marks: a 1-D threshold with the fewest errors, and the default on ties.
- `verdict(take, bars)` returns `("ready"|"voiceover"|"no", reason)`.
- `mark(db, tid, mark, why)`.
- Tests:
  - `test_take_scores_from_looks_and_speech`;
  - `test_verdicts_follow_picture_and_sound`;
  - `test_marks_move_the_bars_and_win`.

### Task 4: Search, More like this, cutting by verdict
**Files:** `takes.py`, `test_glimpse.py`
- `search(..., sort=None, like=None)`:
  - every row gets `verdict` and `reason`;
  - `use` takes yes (ready), voiceover, no, or unchecked (no scores);
  - `sort='best'` puts ready first, then voiceover, then no, each by the mean of its available scores;
  - `like=tid` ranks by cosine of the mean frame vectors, keeps similarity ≥ 0.85 (or the top 30), then sorts best first.
- `cut_good` cuts every take whose verdict isn't "no".
- Tests: `test_best_first_and_more_like_this`, and update the cut test.

### Task 5: API, app, CLI
**Files:** `server.py`, `static/app.js`, `static/app.css`, `glimpse.py`, `README.md`
- Server:
  - `/api/takes` gets `sort` and `like`;
  - `GET /api/takes/{tid}`;
  - `POST /api/takes/{tid}/mark {mark: 1|0|null, why}`;
  - `GET /api/bars`.
- App:
  - chips: All, A-roll, B-roll, Ready, Picture only, Not usable, plus a Best first toggle;
  - a line explaining the bars;
  - the take card shows the verdict and a checks row;
  - the take panel has Good / Bad (eyes, soft, can't hear, other) and More like this.
- CLI: `takes --best`, `--like TID`, `--check`.
- Indexer order: build_missing → look_missing → speech_missing → score_takes → cut_good.

### Task 6: Run on Acme Spa and verify
- `glimpse.py takes -p acme-spa --check`, then `--cut`.
- Compare against the known shots:
  - Speaker C reading the card is not Ready;
  - the first sofa clip is not Ready;
  - Speaker A's clear talking takes are Ready;
  - Speaker B's talking takes are Picture only.
- Browser: the chips, Best first, More like this on a sofa take, and a mark that changes a bar.
