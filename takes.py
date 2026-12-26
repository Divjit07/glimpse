"""Takes: every file split into the stretches an editor picks from.

A take starts where the picture changes (the camera moved to something new) or where someone starts or stops
talking. A steady stretch longer than MAX_TAKE is cut into equal pieces, and long talking is cut at sentence
ends, so a 17-minute interview or treatment becomes moments you can pick. A-roll: someone in frame, talking.
B-roll: the rest. Auto takes are a first pass; a reviewed shot log (the footage-logger's shotlog.json,
loaded with `glimpse.py takes --load`) replaces a file's takes with checked ones.
"""
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageStat

import checks
import media
import store
import tagger
from search import SPOKEN_BOOST, TAG_BOOST, _patterns, _share, _words

CUT = 0.85          # neighbouring frames less alike than this (CLIP cosine): a new shot
MAX_TAKE = 12.0     # seconds; a longer steady stretch is cut into equal pieces
MAX_SPOKEN = 25.0   # longer talking is cut at the next sentence end
MIN_TAKE = 2.0
PAUSE = 1.0         # a shorter pause keeps talking in one take
DARK = 40           # mean brightness (0-255) under this: too dark as it is
SOFT = 0.4          # sharpness under this share of the file's median: blurred (a whip pan, focus hunting)
SILENT = -70        # dB: a half second this quiet is no sound at all (a wireless mic dropping out)
DROPOUTS = 0.1      # a take with this share of silent half seconds has its sound cutting out
FAINT = -40         # dB: someone talking whose loud moments stay under this is too far from the mic
LIKE = 0.85         # CLIP cosine of two takes' mean frames: the same kind of shot (More like this)
SPLIT = "everyone looks at the lens (split from take"  # starts the note of a take made by split_groups
GROUP_RUN = 3       # looks in a row (one a second) with everyone on the lens that make a take of their own
NUDGE = 3.0         # seconds a take's edge may move to land between sentences instead of inside one
LEAD, TAIL = 0.15, 0.25  # kept before the first word (a breath) and after the last (its tail)


def build_missing(db, data, rebuild=False):
    """Auto takes for files that have none (or all, with rebuild). Reviewed takes are kept."""
    ids = [r[0] for r in db.execute(
        "SELECT id FROM files" if rebuild else "SELECT id FROM files WHERE id NOT IN (SELECT file_id FROM takes)")]
    for fid in ids:
        build(db, data, fid)
    db.commit()
    return len(ids)


def build(db, data, fid):
    if db.execute("SELECT 1 FROM takes WHERE file_id=? AND source!='auto' LIMIT 1", (fid,)).fetchone():
        return
    f = db.execute("SELECT path, kind, duration FROM files WHERE id=?", (fid,)).fetchone()
    db.execute("DELETE FROM takes WHERE file_id=?", (fid,))
    frames, dur = _frames(db, fid), f["duration"] or 0.0
    spans = _spans(frames, _talking(db, fid), dur) if f["kind"] != "image" and dur else [(0.0, dur)]
    looks, sound = _looks(data, frames), _sound(f["path"])
    for a, b in spans:
        _insert(db, fid, a, b, frames, looks, sound=sound)


def _frames(db, fid):
    return [{"t": r["t"], "image": r["image"], "emb": store.from_blob(r["emb"])} for r in db.execute(
        "SELECT t, image, emb FROM frames WHERE file_id=? AND emb IS NOT NULL ORDER BY t", (fid,))]


def _talking(db, fid):
    """Runs of speech: lists of (start, stop) sentences with pauses under PAUSE between them."""
    runs = []
    for a, b in db.execute("SELECT start, stop FROM segments WHERE file_id=? ORDER BY start", (fid,)):
        if runs and a - runs[-1][-1][1] < PAUSE:
            runs[-1].append((a, b))
        else:
            runs.append([(a, b)])
    return runs


def _spans(frames, runs, dur):
    inside_talk = lambda c: any(r[0][0] + 0.5 < c < r[-1][1] - 0.5 for r in runs)
    cuts = {0.0, dur}
    for x, y in zip(frames, frames[1:]):
        c = (x["t"] + y["t"]) / 2
        if float(x["emb"] @ y["emb"]) < CUT and not inside_talk(c):  # never cut someone off mid-sentence
            cuts.add(c)
    for run in runs:
        cuts.update((run[0][0], run[-1][1]))
        start = run[0][0]
        for _, b in run:
            if b - start >= MAX_SPOKEN:
                cuts.add(b)
                start = b
    cuts = sorted(c for c in cuts if 0 <= c <= dur)
    spans = []
    for a, b in zip(cuts, cuts[1:]):
        if spans and b - a < MIN_TAKE:  # a sliver joins the take before it
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((a, b))
    if len(spans) > 1 and spans[0][1] - spans[0][0] < MIN_TAKE:
        spans[:2] = [(spans[0][0], spans[1][1])]
    out = []
    for a, b in spans:
        talk = sum(max(0, min(b, y) - max(a, x)) for r in runs for x, y in r) / max(b - a, 1e-6)
        n = 1 if talk >= 0.5 else math.ceil((b - a) / MAX_TAKE)
        out += [(a + (b - a) * i / n, a + (b - a) * (i + 1) / n) for i in range(n)]
    return [(round(a, 2), round(b, 2)) for a, b in out]


def _sound(path):
    """Loudness (dB) of each half second of a file's own sound; None when there is none to measure."""
    if not Path(path).is_file():
        return None
    try:
        a = media.load_audio(path)
    except subprocess.CalledProcessError:  # no sound track
        return None
    k = len(a) // 8000
    return 10 * np.log10((a[:k * 8000].reshape(k, 8000) ** 2).mean(1) + 1e-18) if k else None


def _looks(data, frames):
    """(brightness, sharpness) per frame, from the saved preview frames."""
    out = []
    for fr in frames:
        with Image.open(data / fr["image"]) as im:
            g = im.convert("L")
            g.thumbnail((320, 320))
            out.append((ImageStat.Stat(g).mean[0], ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0]))
    return out


def _insert(db, fid, a, b, frames, looks=None, source="auto", kind=None, about=None, notes=None,
            usable=None, best=0, sound=None, heard=None):
    mid = (a + b) / 2
    inside = [i for i, fr in enumerate(frames) if a <= fr["t"] <= b]
    if not inside and frames:  # shorter than the gap between sampled frames
        inside = [min(range(len(frames)), key=lambda i: abs(frames[i]["t"] - mid))]
    thumb = frames[min(inside, key=lambda i: abs(frames[i]["t"] - mid))]["image"] if inside else None
    lines = db.execute("SELECT start, stop, text, en FROM segments WHERE file_id=? AND stop>? AND start<? "
                       "ORDER BY start", (fid, a, b)).fetchall()
    said = " ".join(r["en"] or r["text"] for r in lines) or None
    labels = [n for _, n, _ in tagger.label_picks(db, np.stack([frames[i]["emb"] for i in inside]))] if inside else []
    if kind is None:
        talk = sum(max(0, min(b, r["stop"]) - max(a, r["start"])) for r in lines) / max(b - a, 1e-6)
        faces = db.execute("SELECT 1 FROM faces WHERE file_id=? AND t BETWEEN ? AND ? LIMIT 1", (fid, a, b)).fetchone()
        kind = "A" if talk >= 0.5 and faces else "B"
    if looks and inside:
        median = float(np.median([s for _, s in looks])) or 1.0
        if np.median([looks[i][0] for i in inside]) < DARK:  # dark frames also look soft: say the cause
            notes, usable = "too dark", 0
        elif np.median([looks[i][1] for i in inside]) < SOFT * median:
            notes, usable = "blurred", 0
    level = sound[int(a * 2):math.ceil(b * 2)] if sound is not None and usable is None else []
    if len(level) and np.mean(level <= SILENT) >= DROPOUTS:  # a sound problem: the picture can still go under a voiceover
        notes, heard = "sound cuts out (mic dropouts)", 0
    elif len(level) and kind == "A" and np.percentile(level, 80) < FAINT:
        notes, heard = "sound too faint", 0
    db.execute("INSERT INTO takes(file_id, start, stop, kind, about, notes, usable, best, source, thumb, said, labels, heard) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (fid, a, b, kind, about, notes, usable, best, source, thumb, said, json.dumps(labels), heard))


def load_log(db, data, log):
    """Load a reviewed shot log ({"clips": [{"file", "segments", "exclude"}]}, the footage-logger's format). Its
    segments become usable takes; the rest of the file keeps its automatic cuts, and cuts inside an exclude range
    are marked not usable with its reason. Clips are matched by full path, else by file name when only one file has it."""
    files = db.execute("SELECT id, path, kind, duration FROM files").fetchall()
    by_path = {r["path"]: r for r in files}
    by_name = {}
    for r in files:
        by_name.setdefault(Path(r["path"]).name.lower(), []).append(r)
    loaded, missing = 0, []
    for clip in log.get("clips", []):
        named = by_name.get(Path(clip["file"]).name.lower(), [])
        f = by_path.get(clip["file"]) or (named[0] if len(named) == 1 else None)
        if f is None:
            missing.append(clip["file"])
            continue
        fid, dur, frames = f["id"], f["duration"] or 0.0, _frames(db, f["id"])
        db.execute("DELETE FROM takes WHERE file_id=?", (fid,))
        picks = [(float(s["in"]), float(s["out"])) for s in clip.get("segments", [])]
        for s in clip.get("segments", []):
            notes = " · ".join(str(s[k]) for k in ("angle", "scale", "motion", "notes") if s.get(k))
            _insert(db, fid, float(s["in"]), float(s["out"]), frames, source="review",
                    kind="A" if str(s.get("kind", "B")).upper().startswith("A") else "B",
                    about=s.get("subject"), notes=notes or None, usable=1, best=int(bool(s.get("best"))))
        out = [(float(x["in"]), float(x["out"]), x.get("why")) for x in clip.get("exclude", [])]
        spans = _spans(frames, _talking(db, fid), dur) if f["kind"] != "image" and dur else []
        looks, sound = _looks(data, frames), _sound(f["path"])
        for a, b in _pieces(spans, picks, [t for x in out for t in x[:2]]):
            why = next((w for x0, x1, w in out if x0 <= (a + b) / 2 < x1), None)
            if why and "picture works" in why:  # the reviewer ruled out only its sound (unsure: measured instead)
                _insert(db, fid, a, b, frames, source="review", notes=why, heard=None if store.UNSURE in why else 0)
            elif why:
                _insert(db, fid, a, b, frames, source="review", notes=why, usable=0)
            else:
                _insert(db, fid, a, b, frames, looks, sound=sound)
        loaded += 1
    db.commit()
    return loaded, missing


def _pieces(spans, holes, cuts):
    """The automatic spans minus the reviewed picks (holes), split again where an exclude range starts or stops."""
    out = []
    for a, b in spans:
        parts = [(a, b)]
        for h0, h1 in holes:
            parts = [p for x, y in parts for p in ((x, min(y, h0)), (max(x, h1), y)) if p[1] - p[0] >= MIN_TAKE]
        for x, y in parts:
            pts = [x] + sorted(c for c in set(cuts) if x < c < y) + [y]
            out += [(p, q) for p, q in zip(pts, pts[1:]) if q - p >= MIN_TAKE]
    return out


RANK = {"ready": 0, "voiceover": 1, "no": 2}
CHECKED = {"A": ("eyes", "focus", "clear"), "B": ("focus",)}  # the scores a take's verdict rests on


def quality(r):
    """How good a take is within its verdict: its own mark first, then the mean of the checks that judge it."""
    scores = [r[c] for c in CHECKED.get(r["kind"], ()) if r[c] is not None]
    return (0 if r["mark"] == 1 else 1, -(sum(scores) / len(scores)) if scores else 0)


def search(db, q="", kind=None, use=None, person=None, tag=None, limit=200, embed=None, sort=None, like=None):
    """Takes, best match first for a query, else in filming order. use: yes (ready), voiceover (picture only), no, or
    unchecked. sort='best': ready first, then picture only, then not usable, the best of each first. like: a take id;
    only takes that look like it, usable first."""
    rows = [dict(r) for r in db.execute(
        "SELECT t.*, f.path FROM takes t JOIN files f ON f.id=t.file_id ORDER BY f.mtime, f.path, t.start")]
    bars = checks.bars(db)
    for r in rows:
        r["labels"] = json.loads(r["labels"] or "[]")
        r["name"], r["t"], r["score"] = Path(r["path"]).name, r["start"], 0.0
        r["verdict"], r["reason"] = checks.verdict(r, bars)
    if like is not None:
        vecs = _vectors(db, rows)
        if like not in vecs:
            return []
        for r in rows:
            r["like"] = float(vecs[r["id"]] @ vecs[like]) if r["id"] in vecs else -1.0
        rows = [r for r in rows if r["id"] != like and r["like"] >= LIKE]
    if kind:
        rows = [r for r in rows if r["kind"] == kind]
    if use == "unchecked":
        rows = [r for r in rows if r["mark"] is None and r["eyes"] is None and r["focus"] is None and r["clear"] is None]
    elif use:
        want = {"yes": "ready", "voiceover": "voiceover", "no": "no"}[use]
        rows = [r for r in rows if r["verdict"] == want]
    if tag:
        rows = [r for r in rows if tag.lower() in (n.lower() for n in r["labels"])]
    if person is not None:
        seen = db.execute("SELECT file_id, t FROM faces WHERE person_id=?", (person,)).fetchall()
        rows = [r for r in rows if any(f == r["file_id"] and r["start"] <= t <= r["stop"] for f, t in seen)]
    if q:
        _score(db, q, rows, embed)
        rows.sort(key=lambda r: -r["score"])
    if like is not None:
        rows.sort(key=lambda r: (RANK[r["verdict"]], -r["like"]))
    elif sort == "best":  # a search keeps its best match first; only the takes you can't use go last
        rows.sort(key=(lambda r: r["verdict"] == "no") if q else (lambda r: (RANK[r["verdict"]], *quality(r))))
    return rows[:limit]


def _frame_vectors(db):
    """Each file's preview-frame vectors: {file_id: [(t, vector)]}."""
    frames = {}
    for r in db.execute("SELECT file_id, t, emb FROM frames WHERE emb IS NOT NULL"):
        frames.setdefault(r["file_id"], []).append((r["t"], store.from_blob(r["emb"])))
    return frames


def _vectors(db, rows):
    """What each take looks like: the mean of its frames' vectors (the nearest frame for a short take), unit length."""
    frames, out = _frame_vectors(db), {}
    for r in rows:
        if fs := frames.get(r["file_id"]):
            inside = [e for t, e in fs if r["start"] <= t <= r["stop"]]
            mid, half = (r["start"] + r["stop"]) / 2, (r["stop"] - r["start"]) / 2
            if not inside and abs((near := min(fs, key=lambda x: abs(x[0] - mid)))[0] - mid) <= half + 3:
                inside = [near[1]]  # a take shorter than the gap between preview frames
            if inside:
                v = np.mean(inside, axis=0)
                out[r["id"]] = v / (np.linalg.norm(v) or 1)
    return out


def _score(db, q, rows, embed):
    if embed is None:
        from ai import embed_text as embed
    frames = _frame_vectors(db)
    query = embed(f"a photo of {q}")
    sims = {fid: (np.array([t for t, _ in fs]), np.stack([e for _, e in fs]) @ query) for fid, fs in frames.items()}
    pats = _patterns(_words(q))
    for r in rows:
        if r["file_id"] in sims:
            ts, ss = sims[r["file_id"]]
            near = (ts >= r["start"]) & (ts <= r["stop"])
            i = int(np.flatnonzero(near)[ss[near].argmax()]) if near.any() else int(np.abs(ts - r["t"]).argmin())
            r["score"], r["t"] = float(ss[i]), min(max(float(ts[i]), r["start"]), r["stop"])
        if pats:
            r["score"] += SPOKEN_BOOST * _share(pats, r["said"] or "")
            r["score"] += TAG_BOOST * _share(pats, " ".join([r["about"] or "", r["notes"] or "", *r["labels"],
                                                         Path(r["path"]).stem]))  # your file names count too


def _edges(a, b, lines, sound, dur):
    """A take's start and stop moved out of any spoken line: to the nearest sentence edge within NUDGE that keeps
    the take MIN_TAKE long, else (one long run-on line) to the quietest half second within 2 s. lines: (start, stop)
    of what was said; sound: loudness per half second (_sound), or None."""
    def inside(t):
        return next(((s, e) for s, e in lines if s + 0.15 < t < e - 0.15), None)

    def quiet(t):
        lo, hi = max(0, int((t - 2) * 2)), min(len(sound), int((t + 2) * 2) + 1) if sound is not None else 0
        return (lo + int(np.argmin(sound[lo:hi]))) / 2 + 0.25 if hi > lo else t

    if line := inside(a):
        s, e = line
        pick = next((x for d, x in sorted([(abs(a - s), s - LEAD), (abs(a - e), e + 0.1)])
                     if d <= NUDGE and b - x >= MIN_TAKE), None)
        a = quiet(a) if pick is None else pick
    if line := inside(b):
        s, e = line
        pick = next((x for d, x in sorted([(abs(b - e), e + TAIL), (abs(b - s), s - 0.1)])
                     if d <= NUDGE and x - a >= MIN_TAKE), None)
        b = quiet(b) if pick is None else pick
    return round(max(0.0, a), 2), round(min(dur or b, b), 2)


def split_groups(db, only=()):
    """A group take that fails because someone looks away gets a take of its own for each stretch (GROUP_RUN looks or
    more) where everyone faces the lens, its edges between sentences. The long take stays. only: just these take ids, one person
    in frame included. Returns how many were added."""
    made, bars = 0, checks.bars(db)
    for t in db.execute("SELECT t.*, f.path, f.duration FROM takes t JOIN files f ON f.id=t.file_id "
                        "WHERE t.kind='A' AND t.mark IS NULL AND t.usable IS NOT 0").fetchall():
        note = f"{SPLIT} {t['id']})"
        if only and t["id"] not in only or t["eyes"] is None or t["eyes"] >= bars["eyes"] or db.execute(
                "SELECT 1 FROM takes WHERE file_id=? AND notes LIKE ?", (t["file_id"], note + "%")).fetchone():
            continue
        looks = [(r["t"], [x for x in json.loads(r["faces"]) if x["box"][2] >= checks.SMALL])
                 for r in db.execute("SELECT t, faces FROM looks WHERE file_id=? ORDER BY t", (t["file_id"],))]
        inside = [(s, faces) for s, faces in looks if t["start"] <= s < t["stop"]]
        group = max((len(faces) for _, faces in inside), default=0)
        if group < (1 if only else 2):
            continue
        # a face Vision didn't find might be turned away, so everyone has to be seen
        good = {s for s, faces in looks if len(faces) >= group and all(map(checks.on_camera, faces))}
        runs = []
        for s, _ in inside:
            if s in good and runs and s - runs[-1][-1] < 1.5:
                runs[-1].append(s)
            elif s in good:
                runs.append([s])
        lines = [tuple(r) for r in db.execute("SELECT start, stop FROM segments WHERE file_id=?", (t["file_id"],))]
        sound = _sound(t["path"]) if lines else None
        for run in runs:
            if len(run) < GROUP_RUN:
                continue
            a, b = _edges(run[0], run[-1], lines, sound, t["duration"])
            seen = [s in good for s, _ in looks if a <= s < b]
            if b - a < MIN_TAKE or not seen or np.mean(seen) < bars["eyes"]:  # whole sentences reach into looking away
                continue
            _insert(db, t["file_id"], a, b, _frames(db, t["file_id"]), source=t["source"], kind="A", about=t["about"],
                    notes=note + ("; sound not clear" if t["heard"] == 0 else ""), heard=t["heard"])
            made += 1
    db.commit()
    return made


def _clip_name(tid, a, b):
    return f"{tid}-{a:.2f}-{b:.2f}.mp4"


def clip_path(db, data, tid):
    """The take's own cut (cut_good), or None while it has none."""
    t = db.execute("SELECT start, stop FROM takes WHERE id=?", (tid,)).fetchone()
    path = Path(data) / "takes" / _clip_name(tid, t["start"], t["stop"]) if t else None
    return path if path and path.is_file() else None


def cut_good(db, data, say=None):
    """Cut every video take that isn't Not usable (checks.verdict) from its original into data/takes, at full quality, once; first move
    its edges out of spoken lines. Cuts of takes that changed or are gone are removed (kept while their original is
    missing, an unplugged drive say). Returns how many cuts were made."""
    folder = Path(data) / "takes"
    folder.mkdir(exist_ok=True)
    keep, made, bars = set(), 0, checks.bars(db)
    for f in db.execute("SELECT DISTINCT f.id, f.path, f.duration FROM files f JOIN takes t ON t.file_id=f.id "
                        "WHERE f.kind='video'").fetchall():
        good = [t for t in db.execute("SELECT * FROM takes WHERE file_id=? ORDER BY start", (f["id"],)).fetchall()
                if checks.verdict(t, bars)[0] != "no"]
        if not Path(f["path"]).is_file():
            keep |= {_clip_name(t["id"], t["start"], t["stop"]) for t in good}
            continue
        done = {t["id"] for t in good if (folder / _clip_name(t["id"], t["start"], t["stop"])).is_file()}  # cut = edges snapped
        keep |= {_clip_name(t["id"], t["start"], t["stop"]) for t in good if t["id"] in done}
        todo = [t for t in good if t["id"] not in done]
        lines = [(r["start"], r["stop"]) for r in db.execute("SELECT start, stop FROM segments WHERE file_id=?", (f["id"],))] if todo else []
        sound = _sound(f["path"]) if lines else None
        for t in todo:
            a, b = t["start"], t["stop"]
            if not (t["notes"] or "").startswith(SPLIT):  # moving those again could reach into looking away
                a, b = _edges(a, b, lines, sound, f["duration"])
            if (a, b) != (t["start"], t["stop"]):
                db.execute("UPDATE takes SET start=?, stop=? WHERE id=?", (a, b, t["id"]))
                db.commit()
            name = _clip_name(t["id"], a, b)
            keep.add(name)
            try:
                media.cut_take(f["path"], a, b, folder / name)
            except (subprocess.SubprocessError, OSError, KeyError, IndexError) as e:  # one bad take (or a hang) doesn't stop the rest
                if say:
                    say(f"couldn't cut take {t['id']} from {Path(f['path']).name}: {getattr(e, 'stderr', '') or e}"[:300])
                continue
            made += 1
            if say:
                say(f"cut take {t['id']} ({b - a:.1f} s) from {Path(f['path']).name}")
    for old in folder.glob("*.mp4"):
        if old.name not in keep:
            old.unlink()
    return made
