# Glimpse

[Vision](PRODUCT.md) · [45-feature roadmap](docs/FEATURE_ROADMAP.md) · [Current progress](docs/PROGRESS.md) · [Developer guide](AGENTS.md) · [Claude Code](CLAUDE.md) · [All docs](docs/README.md)

This guide describes the app on this branch. The roadmap covers what comes next.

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
uv run glimpse.py serve      # then open http://127.0.0.1:8765
uv run glimpse.py up --open  # or: start it in the background (nothing happens if it's already running)
```

- **Clients:** each client gets a library of their own (footage, labels, people and brand kit stay
  apart). Pick **New client…** in the menu next to the Glimpse mark, give a name and a niche. The niche
  sets the starting labels: `spa` (also `beauty`, `salon`) has its own; any other niche starts from a
  general set (talking to camera, hands at work, product, interior, exterior, team…) and you teach the rest.
- **Upload:** drop the shoot (files or whole folders) and the brand kit (the guide PDF, logos, fonts) on
  the Upload page. Footage is copied byte for byte to `~/Movies/Glimpse/<Client>/raw/<date>/` and indexed
  by itself; the kit goes to `~/Movies/Glimpse/<Client>/brand-kit/`. When the director has written
  `BRAND.md` from the kit, the page shows its colours.
- From an iPhone, AirDrop from Photos with **Options → All Photos Data** to send the untouched originals,
  or use a cable and Image Capture for long or ProRes shoots. Messaging apps and share links recompress.
- **People:** click a face to see only that person's files. Use **Rename** to name someone;
  give two groups the same name to merge them. Typing a name in search filters by that face.
- Speech is cleaned first (DeepFilterNet takes out noise and room sound, then quiet stretches are levelled up) and kept as `files/<id>/voice.flac` for the edit. NVIDIA Parakeet v3 transcribes it (English and 24 other European languages; Whisper tells the language and writes the rest), with English under each line when it isn't English. Install DeepFilterNet's `deep-filter` tool for the noise step; without it the speech is only levelled.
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
uv run glimpse.py new "Acme Spa" --niche spa                        # a client and its folders
uv run glimpse.py projects                                          # every client, with its slug
uv run glimpse.py index -p acme-spa                                 # index the client's raw folder (or give a folder)
uv run glimpse.py teach -p acme-spa "gift card" "a hand holding a gift card"   # a new AI label
uv run glimpse.py brand -p acme-spa                                 # the brand kit's files, its PDF pages as images, BRAND.md
uv run glimpse.py takes "nurse before" -p acme-spa --use yes        # takes: in/out, A-roll or B-roll, ready or not
uv run glimpse.py takes -p acme-spa --best --kind A                 # talking takes, ready ones first, best of each first
uv run glimpse.py takes -p acme-spa --like 112                      # takes that look like take 112
uv run glimpse.py takes -p acme-spa --check                         # check every take again (eyes, focus, words)
uv run glimpse.py takes -p acme-spa --split                         # group takes: a clip for each stretch where everyone looks at the lens (solo takes too: --split 525 541)
uv run glimpse.py takes -p acme-spa --load shotlog.json             # load a reviewed shot log (footage-logger JSON)
uv run glimpse.py find "close-up of a facial treatment" --limit 5   # best files, their moments, labels
uv run glimpse.py find "book now" --json                              # what someone said, as JSON
uv run glimpse.py find --label "wide shot" --json                    # browse by label, no words needed
uv run glimpse.py labels                                              # every label and how many files
```

`-p <client>` picks the client; it can be left out while there is only one. While the app is running,
`find` asks it instead of loading the search model itself: about 0.1 s a search instead of about 10 s.

Each result gives the file's full path, its kind, length, upright width×height, the moments that
match (`0:08 said "…"`, or the frames that look closest) and its labels, which is what an edit needs.
In the browser, every control has a name and every view has its own address, so Claude's browser
can open `http://127.0.0.1:8765/?q=…` and read the page too.

## Which takes you can use

Every take is checked three ways, from 0 to 100% of the take:

- **Eyes on the lens:** everyone in frame looks into the camera, read once a second with Apple's Vision framework
  (`faces.swift`, built the first time). A head turned to the others, eyes down on a card or a mic, eyes to the side: off.
  Someone at the edge of the frame turns their head to face the lens; that counts as on.
- **Faces sharp:** no face far softer than the file's faces usually are, or than the sharpest face beside it.
- **Words clear:** how sure the speech model is of the words, times how far the voice rises above the room
  (6 dB or less: lost in it; 20 dB: clean). A voice the room drowns can still be transcribed word for word.

Each take then gets a verdict. **Ready**: picture and words pass. **Picture only**: the picture passes but the words
don't (a mic that cut out, a voice too faint or too close to the room noise); use it under a voiceover.
**Not usable**: eyes off the lens on a talking take, a soft face, too dark or blurred, or ruled out by a reviewer.
B-roll is judged on its picture alone. Each check starts with a bar at 70%.

**Teach it:** open a take and press **Good**, or **Bad** with the reason. Your mark always wins for that take, and the
bars move to fit all your marks: a take you call good at 60% eyes brings the eyes bar down to let it in.
**Best first** puts Ready takes first, then Picture only, the best of each first. **More like this** on a take lists the
takes that look like it (the same set-up: the sofa, the door), usable ones first.

## Takes play only their own cut

Every take that isn't Not usable is cut from its original into `data/projects/<client>/takes/` at full quality (HEVC; HDR kept; 40 Mbps at 4K), after its edges move out of any spoken sentence. Indexing does it; `uv run glimpse.py takes -p <client> --cut` does it on demand. A take opens on its own cut and stops where the take does; until it's cut, the full file plays from the take's start and pauses at its end.

## What's where

| File | Does |
|---|---|
| `glimpse.py` | the commands: `new`, `projects`, `index`, `serve`, `find`, `labels`, `teach`, `brand`, `takes` |
| `pdfpages.swift` | renders a brand guide's pages to PNG with macOS's PDFKit, for `brand` |
| `takes.py` | splits each file into takes (picture changes, speech), flags dark or blurred ones, loads reviewed shot logs (the rest of each file keeps its automatic cuts), Best first, More like this |
| `checks.py`, `faces.swift` | each take's checks (eyes on the lens, faces sharp, words clear), its verdict, your marks and the bars they set; `faces.swift` reads faces with Apple's Vision framework |
| `projects.py` | clients: each one's library folder, footage and brand-kit folders, and safe uploads |
| `indexer.py` | walks folders, makes previews, runs the AI, groups faces |
| `ai.py` | Apple MobileCLIP2-S2 (search and tags), NVIDIA Parakeet TDT 0.6B v3 through parakeet-mlx (transcripts, CC-BY 4.0), Whisper large-v3-turbo (which language; transcripts for other languages), Helsinki-NLP Opus-MT (English, CC-BY 4.0), OpenCV YuNet + SFace (faces). Change `CLIP_ARCH` to try another search model: the next `index` or `serve` re-embeds saved frames automatically |
| `tagger.py` | the labels: the AI vocabulary, the facts read from each file, renames, merges and deletes |
| `media.py` | ffmpeg / sips helpers |
| `search.py` | ranking |
| `server.py`, `static/` | the app: `index.html`, `app.css`, `app.js`; `vendor/` holds GSAP 3.15 and its Flip plugin (GSAP's free "no charge" licence), `fonts/` holds Archivo (SIL Open Font License) |
| `data/projects/<client>/` | each client's library index, previews and face crops (delete one to start that client over) |
| `models/` | the two face models, and `faces` (built from `faces.swift`) |

Check: `uv run python test_glimpse.py`

## Credits and licences

- Glimpse itself: MIT licence, in `LICENSE`. Use it, change it and share it; keep the licence notice.
- Search: Apple's MobileCLIP2 through open_clip; speech: NVIDIA Parakeet through parakeet-mlx, cleaned by DeepFilterNet, Whisper through faster-whisper for the language; English: Helsinki-NLP Opus-MT;
  faces: YuNet and SFace from OpenCV Zoo. All are downloaded from their publishers on first use, under their own licences.
- Motion: GSAP and its Flip plugin (`static/vendor`), under GSAP's free standard licence: https://gsap.com/standard-license
- Type: Archivo by Omnibus-Type (`static/fonts`), under the SIL Open Font License 1.1, in `static/fonts/OFL.txt`.
