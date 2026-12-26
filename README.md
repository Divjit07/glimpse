# Glimpse

[Vision](PRODUCT.md) · [45-feature roadmap](docs/FEATURE_ROADMAP.md) · [Current progress](docs/PROGRESS.md) · [Developer guide](AGENTS.md) · [Claude Code](CLAUDE.md) · [All docs](docs/README.md)

This guide describes the original Mac implementation. The roadmap covers the transition to industry-neutral defaults. Some features below still reflect the original label set.

A private, local media library for your Mac: search photos, videos and audio by describing
them ("woman opening a door") or by what someone said, browse people by face, and play
anything (MXF, AVI and other formats get a browser-friendly copy automatically).
Media indexing runs locally. Initial setup downloads packages and models.

Built by [Divjit Singh](https://github.com/Divjit07).

## Install (once per Mac)

Needs a Mac, ideally Apple silicon (M1 or later). It uses macOS tools for iPhone photos and fast video conversion.

```bash
brew install uv ffmpeg          # Homebrew: https://brew.sh
git clone https://github.com/Divjit07/glimpse.git glimpse && cd glimpse
```

The first `index` downloads about 2 GB of AI models and the Python packages (around 1 GB) once.
After that it works with no internet. Each Mac keeps its own library in `data/`, which is never
committed, so your footage stays on your machine.

## Use it

```bash
uv run glimpse.py index ~/Movies/SomeFolder   # scan a folder; run again to pick up changes
uv run glimpse.py serve                       # then open http://127.0.0.1:8765
```

- Index as many folders as you like; they all land in one library.
- **People:** click a face to see only that person's files. Use **Rename** to name someone;
  give two groups the same name to merge them. Typing a name in search filters by that face.
- Speech is transcribed in its own language, with English under each line when it isn't English.
  English searches find it too. Each new language downloads its translation model (~300 MB) once.
- **Labels** on every file, for reusing footage: what it shows (massage, lounge, team…) and the
  shot (close-up, wide…), each with the share of the clip's frames that show it, plus vertical or
  horizontal, talking or not, people, the month it was filmed ("Nov 2026"), and "offer" when someone
  mentions a deal. Every tile shows them as colour-coded rows (Offer, Yours, Shows, Shot, Filmed, Details),
  with the line where the deal was mentioned, under the clip's real specs: resolution, frame rate, codec.
  The same specs, plus camera and file size, are in the clip's panel and in `glimpse.py find`.
  Click a label to filter. On a file, × removes a label (with Undo) and **Add** puts your own on it.
- The **Your library** sidebar on the left lists every label by kind, with how many files have it; click one to
  filter, click it again to clear. Opening a clip shows its label on the right; × or Esc closes it.
  The panel button at the top left (or the [ key) hides the sidebar for more room, and Glimpse remembers.
- **Night mode:** the moon button in the top bar. It follows your Mac's setting until you choose, then remembers.
- The **Labels** page changes them for the whole library: rename one everywhere, give it another
  label's name to merge the two, delete one from every file, or teach a new one by describing what
  it looks like ("a hand holding a gift card at the front desk"); Glimpse finds the matching shots
  itself. Check the migration guidance before changing index versions.
- The page address always says what is on screen (`/?q=red+light&file=8&t=12`), so any view can be
  bookmarked, shared with someone on the same Mac, or opened directly. `/` jumps to search, Esc
  closes a file.

## Using Glimpse from Claude

Glimpse is built to be driven by Claude (for example a director skill asked to "find shots for this
reel"). From the project folder:

```bash
uv run glimpse.py find "close-up of a facial treatment" --limit 5   # best files, their moments, labels
uv run glimpse.py find "book now" --json                              # what someone said, as JSON
uv run glimpse.py find --label "wide shot" --json                    # browse by label, no words needed
uv run glimpse.py labels                                              # every label and how many files
```

Each result gives the file's full path, its kind, length, upright width×height, the moments that
match (`0:08 said "…"`, or the frames that look closest) and its labels, which is what an edit needs.
In the browser, every control has a name and every view has its own address, so Claude's browser
can open `http://127.0.0.1:8765/?q=…` and read the page too.

## What's where

| File | Does |
|---|---|
| `glimpse.py` | the commands: `index`, `serve`, `find`, `labels` |
| `indexer.py` | walks folders, makes previews, runs the AI, groups faces |
| `ai.py` | Apple MobileCLIP2-S2 (search and tags), Whisper large-v3-turbo (transcripts), Helsinki-NLP Opus-MT (English, CC-BY 4.0), OpenCV YuNet + SFace (faces). Change `CLIP_ARCH` to try another search model: the next `index` or `serve` re-embeds saved frames automatically |
| `tagger.py` | the labels: the AI vocabulary, the facts read from each file, renames, merges and deletes |
| `media.py` | ffmpeg / sips helpers |
| `search.py` | ranking |
| `server.py`, `static/` | the app: `index.html`, `app.css`, `app.js`; `vendor/` holds GSAP 3.15 and its Flip plugin (GSAP's free "no charge" licence), `fonts/` holds Archivo (SIL Open Font License) |
| `data/` | the library index, previews and face crops (delete it to start over) |
| `models/` | the two face models |

Check: `uv run python test_glimpse.py`

## Credits and licences

- Glimpse itself: MIT licence, in `LICENSE`. Use it, change it and share it; keep the licence notice.
- Search: Apple's MobileCLIP2 through open_clip; speech: Whisper through faster-whisper; English: Helsinki-NLP Opus-MT;
  faces: YuNet and SFace from OpenCV Zoo. All are downloaded from their publishers on first use, under their own licences.
- Motion: GSAP and its Flip plugin (`static/vendor`), under GSAP's free standard licence: https://gsap.com/standard-license
- Type: Archivo by Omnibus-Type (`static/fonts`), under the SIL Open Font License 1.1, in `static/fonts/OFL.txt`.
