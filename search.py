"""Ranking: CLIP visual similarity, plus boosts for spoken words, file names and tags; face and tag filters."""
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

import store
import tagger

SPOKEN_BOOST = 1.0    # words someone actually said beat a visual guess
FILENAME_BOOST = 0.5  # CLIP similarity itself sits around 0.1-0.35
TAG_BOOST = 0.5
MOMENT_MARGIN = 0.02  # other frames this close to a file's best match are shown as moments too
MAX_MOMENTS = 4
STOPWORDS = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "for", "is", "it", "we",
             "i", "you", "about", "where", "when", "with", "that", "this", "what", "who", "said",
             "says", "say", "someone", "somebody", "talk", "talks", "talking", "mention", "mentions",
             "they", "them", "their", "there", "he", "she", "his", "her", "our", "us", "my", "me",
             "was", "were", "are", "be"}


def search(db, q="", person=None, tag=None, limit=60, embed=None):
    q = (q or "").strip()
    if q and person is None:
        q, person = _person_in_query(db, q)
    allowed = None
    if person is not None:
        allowed = {r[0] for r in db.execute(
            "SELECT DISTINCT file_id FROM faces WHERE person_id=?", (person,))}
    if tag:
        tagged = {r[0] for r in db.execute(
            "SELECT file_id FROM tags WHERE tag=? AND source != 'hidden'", (tag,))}
        allowed = tagged if allowed is None else allowed & tagged

    if q:
        if embed is None:
            from ai import embed_text as embed
        hits = {}
        _visual(db, q, embed, hits)
        _described(db, q, hits)
        _spoken(db, q, hits)
        _filename(db, q, hits)
        _tagged(db, q, hits)
        ranked = sorted(hits.items(), key=lambda kv: -kv[1]["score"])
    else:
        ranked = [(r[0], _blank()) for r in
                  db.execute("SELECT id FROM files ORDER BY mtime DESC")]
    ranked = [(fid, h) for fid, h in ranked if allowed is None or fid in allowed][:limit]
    return [_card(db, fid, h) for fid, h in ranked]


def _blank():
    return {"score": 0.0, "t": 0.0, "image": None, "snippet": None, "why": [], "moments": []}


def _like(q):
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _person_in_query(db, q):
    """'Sam at the beach' -> filter to Sam's face, search 'at the beach'."""
    for r in db.execute("SELECT id, name FROM people WHERE name IS NOT NULL ORDER BY length(name) DESC"):
        pattern = re.compile(rf"\b{re.escape(r['name'])}\b", re.I)
        if pattern.search(q):
            return re.sub(r"\s+", " ", pattern.sub(" ", q)).strip(), r["id"]
    return q, None


def _visual(db, q, embed, hits):
    rows = db.execute("SELECT file_id, t, image, emb FROM frames WHERE emb IS NOT NULL").fetchall()
    if not rows:
        return
    sims = np.stack([store.from_blob(r["emb"]) for r in rows]) @ embed(f"a photo of {q}")
    per_file = {}
    for r, s in zip(rows, sims):
        per_file.setdefault(r["file_id"], []).append((float(s), r["t"], r["image"]))
    for fid, frames in per_file.items():
        frames.sort(key=lambda x: -x[0])
        score, t, image = frames[0]
        hits[fid] = {**_blank(), "score": score, "t": t, "image": image,
                     "moments": [{"t": t, "why": "looks"} for s, t, _ in frames[:MAX_MOMENTS]
                                 if s >= score - MOMENT_MARGIN]}


def _words(q):
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 1]
    words = [w for w in words if w not in STOPWORDS] or words
    # crude plural folding: "refunds" also finds "refund"; matching is by word start anyway
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words]


def _share(patterns, text):
    """Fraction of query words that start a word in `text` ("card" finds "cards")."""
    text = text.lower()
    return sum(bool(p.search(text)) for p in patterns) / len(patterns)


def _patterns(words):
    return [re.compile(rf"\b{re.escape(w)}") for w in words]


def _described(db, q, hits):
    words = _words(q)
    if not words:
        return
    patterns = _patterns(words)
    best = {}
    for r in db.execute("SELECT file_id,t,caption FROM vision ORDER BY t"):
        score = _share(patterns, r["caption"])
        fid = r["file_id"]
        if score >= .5 and score > best.get(fid, (0,))[0]:
            best[fid] = (score, r)
    for fid, (score, r) in best.items():
        hit = hits.setdefault(fid, _blank())
        hit["score"] += .5 * score
        hit.update(t=r["t"], image=None)
        hit["why"].append("vision")
        hit["moments"].insert(0, {"t":r["t"], "why":"vision", "text":r["caption"]})


def _spoken(db, q, hits):
    """Best transcript line per file by share of query words it contains (any order, >= half)."""
    words = _words(q)
    if not words:
        return
    where = " OR ".join(["text LIKE ? ESCAPE '\\' OR en LIKE ? ESCAPE '\\'"] * len(words))
    rows = db.execute(f"SELECT file_id, start, text, en FROM segments WHERE {where} ORDER BY start",
                      [_like(w) for w in words for _ in (1, 2)])
    patterns = _patterns(words)
    best, said = {}, {}
    for r in rows:  # match the original words or their English translation, whichever fits better
        share, line = max(((_share(patterns, t), t) for t in (r["text"], r["en"]) if t), key=lambda x: x[0])
        if share >= 0.5:
            said.setdefault(r["file_id"], []).append({"t": r["start"], "why": "said", "text": line})
            if share > best.get(r["file_id"], (0,))[0]:
                best[r["file_id"]] = (share, r["start"], line)
    for fid, (share, start, line) in best.items():
        h = hits.setdefault(fid, _blank())
        h.update(score=h["score"] + SPOKEN_BOOST * share, t=start, snippet=line, image=None,
                 moments=said[fid][:MAX_MOMENTS] + h["moments"])
        h["why"].append("said")


def _filename(db, q, hits):
    words = _words(q)
    if not words:
        return
    patterns = _patterns(words)
    for r in db.execute("SELECT id, path FROM files"):
        share = _share(patterns, Path(r["path"]).stem.replace("_", " ").replace("-", " "))
        if share >= 0.5:
            h = hits.setdefault(r["id"], _blank())
            h["score"] += FILENAME_BOOST * share
            h["why"].append("name")


def _tagged(db, q, hits):
    words = _words(q)
    if not words:
        return
    patterns = _patterns(words)
    for r in db.execute("SELECT file_id, group_concat(tag, ' ') AS tags FROM tags "
                        "WHERE source != 'hidden' GROUP BY file_id"):
        share = _share(patterns, r["tags"])
        if share >= 0.5:
            h = hits.setdefault(r["file_id"], _blank())
            h["score"] += TAG_BOOST * share
            h["why"].append("tag")


def _size(image):
    """Upright width and height of a stored frame (only the file header is read)."""
    try:
        with Image.open(store.DATA / image) as im:
            return im.size
    except (OSError, TypeError):
        return None, None


CODECS = {"hevc": "HEVC", "h264": "H.264", "prores": "ProRes", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4"}
RATES = (23.976, 24, 25, 29.97, 30, 47.952, 48, 50, 59.94, 60, 100, 119.88, 120, 240)


def specs(meta, frame):
    """What a photographer checks first: the upright pixel size, frame rate, codec, sound, camera and day filmed.
    frame is a stored frame's (width, height), which is already upright."""
    w, h = meta.get("width"), meta.get("height")
    if w and h and all(frame) and (frame[0] > frame[1]) != (w > h):  # phone clips are stored sideways plus a rotation flag
        w, h = h, w
    n, _, d = str(meta.get("fps") or "").partition("/")
    try:
        fps = float(n) / float(d or 1)
    except (ValueError, ZeroDivisionError):
        fps = 0
    near = min(RATES, key=lambda r: abs(r - fps))
    rate = (f"{near:g} fps" if abs(near - fps) < 0.02 else f"≈{round(fps)} fps") if fps else None  # ≈: variable rate, the average
    vc = meta.get("video_codec")
    day = tagger.filmed_on(meta)
    return {"width": w, "height": h, "rate": rate, "codec": CODECS.get(vc, (vc or "").upper()) or meta.get("format"),
            "audio": bool(meta.get("audio_codec")), "camera": meta.get("camera"),
            "filmed": day.isoformat() if day else None}


def _card(db, fid, h):
    f = db.execute("SELECT path, kind, duration, meta FROM files WHERE id=?", (fid,)).fetchone()
    image = h["image"]
    if image is None:  # nearest frame to the matched moment, else the first
        row = db.execute("SELECT image FROM frames WHERE file_id=? ORDER BY abs(t - ?) LIMIT 1",
                         (fid, h["t"])).fetchone()
        image = row["image"] if row else None
    w, hgt = _size(image)
    moments = sorted({m["t"]: m for m in reversed(h["moments"])}.values(), key=lambda m: m["t"])
    return {"id": fid, "name": Path(f["path"]).name, "path": f["path"], "kind": f["kind"],
            "duration": f["duration"], "width": w, "height": hgt, "moments": moments,
            "t": h["t"], "thumb": image, "snippet": h["snippet"], "why": h["why"],
            "specs": specs(json.loads(f["meta"] or "{}"), (w, hgt)),
            "tags": tagger.visible(db, fid), "score": round(h["score"], 3)}
