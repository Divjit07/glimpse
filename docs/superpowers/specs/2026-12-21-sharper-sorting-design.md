# Sharper sorting: eyes on camera, faces in focus, clear words

Approved by the user on 2026-12-21 ("Build it").

## Why
Glimpse does one job: sort a client's raw footage so the best takes go into reels (the Director and Remake were dropped the same day). The user's bar for a talking take: everyone in frame looks at the lens, faces are sharp, and you can make out every word. On Acme Spa, only 23 takes (8 min) pass today. Another 130 (38 min) are hidden only because the camera mic is quiet, even though their picture is fine. And nothing checks eyes or soft faces: Speaker C reading a card and Speaker C looking down at her mic both got through.

## Goals
- Three scores per take, each 0–1:
  - **eyes**: the share of seconds with everyone in frame looking at the lens;
  - **focus**: the share of seconds with every face sharp;
  - **clear**: the speech model's confidence in the words.
- Two verdicts instead of one:
  - **picture** (problems: dark, blurred, eyes off camera on a talking take, a soft face, a reviewer's exclusion);
  - **sound** (faint, dropouts, words not clear).
- What each take ends up as:
  - **Ready**: picture good, and the sound is clear or doesn't matter (B-roll).
  - **Picture only**: use it under a voiceover.
  - **Not usable**.
- **Best first** sorting, and **More like this** (takes that look like a chosen take, best first).
- **Thumbs**: the user marks a take good, or bad with a reason (eyes, focus, sound, other).
  - A mark always wins for that take.
  - Marks also set each check's bar: a 1-D threshold that best separates the user's good and bad examples, with the starting bar as fallback.

## Non-goals
- Reel ideas inside Glimpse: Claude reads the Ready takes' lines.
- Reel building or editing of any kind.
- Who is speaking.
- Cloud models.

## Approaches
1. **Apple Vision through a small Swift helper (chosen).** Head yaw, pitch and roll, pupil position and face quality.
   - Built into macOS, nothing to install. The repo already runs Swift (`pdfpages.swift`).
   - Tested on the user's two bad shots: Speaker C reading the card has her pupils low in the eye (dy +0.08 to +0.17, against −0.22 to +0.05 when looking at the lens). In the first sofa clip, heads are turned 48–70° or the pupils are far down (dy +0.44).
2. **MediaPipe Face Landmarker (iris landmarks).** Better gaze, but it means installing a new package, which needs the user's OK. Kept in reserve.
3. **YuNet's 5 points (already used).** Head turn only, no gaze: it would miss card-reading.

## How
- `faces.swift` reads faces per picture. It is compiled once to `models/faces`.
- `checks.py`:
  1. samples every video at 1 fps (ffmpeg, ≤1080 wide) and runs the helper;
  2. adds each face's sharpness (variance of edges on the face crop);
  3. stores one row per second in a `looks` table;
  4. scores each take from its seconds and its transcript lines (`segments.conf`, the mean token confidence from Parakeet; exp(avg_logprob) for Whisper);
  5. gives verdicts and bars;
  6. the indexer runs it after takes.
- A face is on camera when:
  - its yaw is within 25° of what a lens-facing head at that spot in the frame shows;
  - its pitch is under 18° down;
  - and, when pupils are found, the pupils sit near the eye centre (dy ≤ 0.07, |dx| ≤ 0.2).
- A face is soft when it is under half the file's median face sharpness, or under half the sharpest face in the same frame.
- Starting bars: eyes 0.7, focus 0.7, clear (set from the voice test). The user's marks move them.
- `cut_good` cuts every take that isn't "Not usable". ffmpeg gets a time limit, so a corrupted file can't hang the job (it did: 2h20m on one take of Speaker C's "voice corrupted" file).
- Existing rows: a take hidden only for sound ("picture works under a voice-over", "sound too faint", dropouts) loses its picture veto and gets sound = not clear.

## Left to the builder
- Exact UI layout, inside the existing card rows and take panel.
- The More like this cut-off, tuned on Acme Spa.
