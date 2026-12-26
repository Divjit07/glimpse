"""Checks on every take: is everyone in frame looking at the lens, are the faces sharp, can you make out the words.

Faces are read once a second with Apple's Vision framework (faces.swift, built into macOS) and kept in `looks`.
Each take then gets three scores from 0 to 1, and a verdict: ready, voiceover (the picture is good, the sound isn't),
or no. The user's own marks always win for their take, and they also move each check's bar.
"""
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageStat

import ai
import media
from ai import MODELS

SWIFT = Path(__file__).with_name("faces.swift")
HELPER = MODELS / "faces"
HALF_FOV = math.radians(30)  # half the frame's width as the camera sees it (a phone's main lens, held upright)
YAW_SLACK = 25               # degrees a lens-facing head may differ from what its place in the frame predicts
DOWN = 18                    # degrees of head pitch past which someone looks down (a card, a phone, their mic)
GAZE_DOWN, GAZE_SIDE = 0.07, 0.2  # pupils this far down, or to the side, of the eye's centre (share of the eye)
SMALL = 0.06                 # faces narrower than this share of the frame are background, not checked for focus
SOFT = 0.5                   # a face under half its own usual sharpness (the same spot in the frame, all file long)
SAME_SPOT = 0.08             # faces whose centres are this close (share of the frame) are taken for the same face
QUIET = -90                  # dB: digital silence (a mic dropping out), not the room's noise
BARS = {"eyes": 0.7, "focus": 0.7, "clear": 0.7}  # where each check starts; the user's marks move it
WHY = {"eyes": "eyes off the lens", "focus": "out of focus", "sound": "can't hear the words", "other": "something else"}
CHECK = {"eyes": "eyes", "focus": "focus", "sound": "clear"}  # the check a bad mark's reason speaks to


def helper():
    """The compiled face reader, built from faces.swift the first time (and again when it changes)."""
    if not HELPER.exists() or HELPER.stat().st_mtime < SWIFT.stat().st_mtime:
        MODELS.mkdir(exist_ok=True)
        part = HELPER.with_name("faces.part")
        try:
            subprocess.run(["swiftc", "-O", "-o", str(part), str(SWIFT)], check=True, capture_output=True, timeout=600)
        except FileNotFoundError:
            raise RuntimeError("Checking faces needs Apple's Swift compiler: run `xcode-select --install` once")
        part.replace(HELPER)
    return str(HELPER)


def read_faces(paths):
    """The faces Vision finds in each picture, in order: [[{box, yaw, pitch, roll, gaze, quality}]]."""
    if not paths:
        return []
    run = subprocess.run([helper()], input="\n".join(map(str, paths)) + "\n", capture_output=True, text=True,
                         check=True, timeout=60 + 2 * len(paths))
    return [json.loads(line)["faces"] for line in run.stdout.splitlines() if line.strip()]


def sharpness(image, box):
    """How much fine detail a face has: the variance of its edges, at one size so big and small faces compare."""
    w, h = image.size
    x, y, bw, bh = box
    crop = image.crop((int(x * w), int(y * h), int((x + bw) * w), int((y + bh) * h))).convert("L")
    if crop.width > 96:
        crop = crop.resize((96, max(1, round(crop.height * 96 / crop.width))))
    return round(ImageStat.Stat(crop.filter(ImageFilter.FIND_EDGES)).var[0], 1)


def look_file(db, data, fid, path):
    """Read the faces in each second of one video into `looks`."""
    seconds = _duration(db, fid) or 0
    with tempfile.TemporaryDirectory() as tmp:
        frames = _stills(path, tmp, seconds, keyframes=True)  # an iPhone puts a keyframe every ~0.9 s: 12x faster
        if len(frames) < 0.8 * seconds:  # keyframes seconds apart: decode every frame instead
            frames = _stills(path, tmp, seconds, keyframes=False)
        rows = []
        for i, (frame, faces) in enumerate(zip(frames, read_faces(frames))):
            with Image.open(frame) as im:
                for f in faces:
                    f["sharp"] = sharpness(im, f["box"])
            rows.append((fid, float(i), json.dumps(faces)))
    db.execute("DELETE FROM looks WHERE file_id=?", (fid,))
    db.executemany("INSERT INTO looks(file_id, t, faces) VALUES (?,?,?)", rows)
    db.commit()


def _stills(path, folder, seconds, keyframes):
    """One picture per second of a video, at most 1080 wide, as JPEGs in folder (replacing any there)."""
    for old in Path(folder).glob("*.jpg"):
        old.unlink()
    subprocess.run(["ffmpeg", "-v", "error", "-y", *(["-skip_frame", "nokey"] if keyframes else []),
                    "-hwaccel", "videotoolbox", "-i", str(path), "-vf", "fps=1,scale='min(1080,iw)':-2", "-q:v", "3",
                    f"{folder}/%05d.jpg"], check=True, capture_output=True, timeout=600 + 3 * seconds)
    return sorted(Path(folder).glob("*.jpg"))


def _duration(db, fid):
    return db.execute("SELECT duration FROM files WHERE id=?", (fid,)).fetchone()[0]


def look_missing(db, data, log=None):
    """Read faces for every video that has none yet. Returns how many were read."""
    done = 0
    todo = db.execute("SELECT id, path FROM files WHERE kind='video' AND id NOT IN (SELECT DISTINCT file_id FROM looks) "
                      "ORDER BY id").fetchall()
    for n, f in enumerate(todo, 1):
        if not Path(f["path"]).is_file():
            continue  # an unplugged drive, a moved file: read it when it's back
        if log:
            log(f"[{n}/{len(todo)}] reading faces in {Path(f['path']).name}")
        try:
            look_file(db, data, f["id"], f["path"])
            done += 1
        except (subprocess.SubprocessError, OSError) as e:  # one unreadable file doesn't stop the rest
            if log:
                log(f"         couldn't read faces: {getattr(e, 'stderr', '') or e}"[:300])
    return done


def on_camera(face):
    """Is this face looking into the lens? Its head turn is compared with what a lens-facing head at that spot in the
    frame shows (someone at the left edge turns right to face the camera), then its pupils must sit near the centre
    of the eyes. Pupils Vision can't find leave it to the head."""
    x, _, w, _ = face["box"]
    if face.get("yaw") is not None:
        expected = -math.degrees(math.atan((x + w / 2 - 0.5) * 2 * math.tan(HALF_FOV)))
        if abs(face["yaw"] - expected) > YAW_SLACK:
            return False
    if (face.get("pitch") or 0) > DOWN:
        return False
    gaze = face.get("gaze")
    return not gaze or (gaze[1] <= GAZE_DOWN and abs(gaze[0]) <= GAZE_SIDE)


def usual_sharpness(seconds):
    """For each face in each second, the median sharpness of the faces at the same spot over the whole file. Faces
    differ by nature (glasses and dark hair give more edges than a soft complexion), so a face is only compared with
    itself. seconds: [[face]], as `looks` keeps them."""
    faces = [f for faces in seconds for f in faces]
    if not faces:
        return [[] for _ in seconds]
    centre = np.array([[f["box"][0] + f["box"][2] / 2, f["box"][1] + f["box"][3] / 2] for f in faces])
    sharp = np.array([f["sharp"] for f in faces])
    near = (np.abs(centre[:, None, :] - centre[None, :, :]) < SAME_SPOT).all(axis=2)
    usual = iter(float(np.median(sharp[row])) for row in near)
    return [[next(usual) for _ in faces] for faces in seconds]


def soft(face, usual):
    """Is this face out of focus: under half of its own usual sharpness (usual_sharpness)? Far-away faces don't count."""
    return face["box"][2] >= SMALL and face["sharp"] < SOFT * usual


def speech_missing(db, data, log=None):
    """How sure the speech model is of each line, for files transcribed before it was kept: their cleaned voice is
    transcribed again and each line's confidence matched to the line starting at the same moment. Returns files done."""
    done = 0
    for (fid,) in db.execute("SELECT file_id FROM segments GROUP BY file_id HAVING COUNT(conf) = 0").fetchall():
        voice = Path(data) / "files" / str(fid) / "voice.flac"
        if not voice.is_file():
            continue
        if log:
            log(f"how clear the words are in file {fid}")
        lines, _ = ai.transcribe(voice)
        for a, _, _, conf in lines:
            db.execute("UPDATE segments SET conf=? WHERE file_id=? AND ABS(start - ?) <= 0.05", (conf, fid, a))
        db.commit()
        done += 1
    return done


def _levels(path):
    """Loudness (dB) of each tenth of a second of a file's own sound, or None."""
    if not Path(path).is_file():
        return None
    try:
        a = media.load_audio(path)
    except subprocess.CalledProcessError:  # no sound track
        return None
    k = len(a) // 1600
    return 10 * np.log10((a[:k * 1600].reshape(k, 1600) ** 2).mean(1) + 1e-12) if k else None


def _clear(a, b, lines, levels):
    """Words you can make out: the model's confidence in them, times how far the voice rises over the room
    (6 dB or less: lost in it; 20 dB or more: clean). None when nobody speaks in the take."""
    over = [(min(b, y) - max(a, x), c) for x, y, c in lines if min(b, y) > max(a, x)]
    if not over or levels is None:
        return None
    known = [(w, c) for w, c in over if c is not None]
    conf = sum(w * c for w, c in known) / sum(w for w, _ in known) if known else 1.0
    x = levels[int(a * 10):int(b * 10)]
    if len(x) < 20:
        return None
    x = x[x > QUIET]
    if len(x) < 20:  # the mic was dead for most of it
        return 0.0
    rise = np.percentile(x, 90) - np.percentile(x, 10)  # loud syllables against the quiet between words
    return round(float(conf * min(1.0, max(0.0, (rise - 6) / 14))), 2)


def score_takes(db, data):
    """Eyes, focus and clear for every take, from its file's looks and speech. Returns how many takes were scored."""
    n = 0
    for f in db.execute("SELECT DISTINCT f.id, f.path FROM files f JOIN takes t ON t.file_id=f.id").fetchall():
        looks = [(r["t"], [x for x in json.loads(r["faces"]) if x["box"][2] >= SMALL])
                 for r in db.execute("SELECT t, faces FROM looks WHERE file_id=? ORDER BY t", (f["id"],))]
        usual = dict(zip((t for t, _ in looks), usual_sharpness([faces for _, faces in looks])))
        lines = db.execute("SELECT start, stop, conf FROM segments WHERE file_id=?", (f["id"],)).fetchall()
        levels = _levels(f["path"]) if lines else None
        for t in db.execute("SELECT id, start, stop FROM takes WHERE file_id=?", (f["id"],)).fetchall():
            seen = [(s, faces) for s, faces in looks if t["start"] <= s < t["stop"] and faces]
            eyes = round(float(np.mean([all(on_camera(x) for x in faces) for _, faces in seen])), 2) if seen else None
            focus = round(float(np.mean([not any(soft(x, u) for x, u in zip(faces, usual[s])) for s, faces in seen])), 2) if seen else None
            db.execute("UPDATE takes SET eyes=?, focus=?, clear=? WHERE id=?",
                       (eyes, focus, _clear(t["start"], t["stop"], lines, levels), t["id"]))
            n += 1
    db.commit()
    return n


def verdict(t, bars):
    """("ready" | "voiceover" | "no", why) for a take. Picture first: anything ruled out, eyes off the lens on a talking
    take, a soft face. Then, on a talking take, the sound: good picture with unclear words goes under a voiceover.
    B-roll is judged on its picture alone. The user's own mark always wins."""
    if t["mark"] == 1:
        return "ready", "you marked it good"
    if t["mark"] == 0:
        return "no", "you marked it: " + WHY.get(t["why"], WHY["other"])
    problems = [t["notes"] or "ruled out"] if t["usable"] == 0 else []
    if t["kind"] == "A" and t["eyes"] is not None and t["eyes"] < bars["eyes"]:
        problems.append(f"eyes off the lens (on it {t['eyes']:.0%} of the take)")
    if t["focus"] is not None and t["focus"] < bars["focus"]:
        problems.append(f"a face out of focus (sharp {t['focus']:.0%} of the take)")
    if problems:
        return "no", "; ".join(problems)
    if t["kind"] == "A" and t["heard"] == 0:
        return "voiceover", t["notes"] or "sound not clear"
    if t["kind"] == "A" and t["clear"] is not None and t["clear"] < bars["clear"]:
        return "voiceover", f"words not clear ({t['clear']:.0%})"
    return "ready", "not checked yet" if t["eyes"] is None and t["focus"] is None and t["clear"] is None else ""


def fit(good, bad, default):
    """The bar that best splits the user's good examples (at or over it) from their bad ones (under it); the starting
    bar when they say nothing against it, and the one nearest it when several split them equally well."""
    if not good and not bad:
        return default
    vals = sorted(set(good + bad))
    picks = {default, round(vals[0] - 0.01, 2), round(vals[-1] + 0.01, 2)}
    picks |= {round((x + y) / 2, 3) for x, y in zip(vals, vals[1:])}
    errors = lambda bar: sum(g < bar for g in good) + sum(b >= bar for b in bad)
    return min(picks, key=lambda bar: (errors(bar), abs(bar - default)))


def bars(db):
    """Each check's bar, learnt from the user's marks: every take marked good is a good example for all its checks;
    a take marked bad is a bad example for the check its reason names."""
    rows = db.execute("SELECT mark, why, eyes, focus, clear FROM takes WHERE mark IS NOT NULL").fetchall()
    return {check: fit([r[check] for r in rows if r["mark"] == 1 and r[check] is not None],
                       [r[check] for r in rows if r["mark"] == 0 and CHECK.get(r["why"]) == check and r[check] is not None],
                       default) for check, default in BARS.items()}


def mark(db, tid, value, why=None):
    """The user's own call on a take: 1 good, 0 bad (why: eyes, focus, sound or other), None to take it back."""
    why = (why or "other") if value == 0 else None
    if value not in (None, 0, 1) or (why and why not in WHY):
        raise ValueError(f"A take is marked good (1), bad (0) with one of {', '.join(WHY)}, or cleared")
    if not db.execute("UPDATE takes SET mark=?, why=? WHERE id=?", (value, why, tid)).rowcount:
        raise KeyError(tid)
    db.commit()
