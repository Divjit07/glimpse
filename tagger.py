"""Classify sampled frames independently by subject, scene, action and composition."""
from pathlib import Path
import calendar
import json
from datetime import datetime
from functools import lru_cache

import numpy as np
from PIL import Image

import ai
import store
import vision

DEFAULTS = json.loads(Path(__file__).with_name("vocabulary.json").read_text(encoding="utf-8"))
UNKNOWN = {
    "about": "a photo of something else",
    "shot": "an abstract or unclear image with no identifiable framing",
    "scene": "a subject with no visible surroundings",
    "action": "a still scene with no visible human activity",
}
KINDS = ["custom", "vision", *DEFAULTS, "format", "sound", "people", "year"]
MIN_SHARE = 0.25  # a label must win at least this share of a file's frames (and always one frame)
SURE = 0.4        # a frame counts for a label only if the model gives it at least this relative score
STRONG = 0.9      # ...and one frame this sure is enough on its own


@lru_cache(32)
def _labels(prompts):
    return np.stack([ai.embed_text(p) for p in prompts])


def _pick(embs, pairs, kind="about"):
    """Labels that win enough frames. CLIP-style zero-shot: softmax over the (label, prompt) pairs, per frame;
    a label with several prompts (two merged AI labels) gets their probabilities added up."""
    names = list(dict.fromkeys(n for n, _ in pairs))
    logits = 100 * embs @ _labels(tuple(p for _, p in pairs)).T
    probs = np.exp(logits - logits.max(1, keepdims=True))
    probs /= probs.sum(1, keepdims=True)
    probs = probs @ np.array([[n == m for m in names] for n, _ in pairs], np.float32)
    best = list(zip((names[i] for i in probs.argmax(1)), probs.max(1)))
    # Relative softmax alone will pick an action even on an unrelated image.
    # Require absolute evidence and relative support against competing prompts.
    # Heuristics for MobileCLIP2-S2, not calibrated probabilities.
    min_share_score = {"action": .90, "shot": .72}.get(kind, SURE)
    floor = {"action": .21, "about": .15, "scene": .19, "shot": .16}[kind]
    best = [(n, p) for (n, p), score in zip(best, logits.max(1))
            if score >= floor * 100 and p >= min_share_score]
    wins = [n for n, p in best]
    strong = {n for n, p in best if p >= STRONG}
    need = max(1, MIN_SHARE * len(embs))
    return [(n, wins.count(n) / len(embs)) for n in dict.fromkeys(wins)
            if n is not None and (wins.count(n) >= need or n in strong)]


def file_tags(db, data, f):
    """(kind, tag, share) for one file row (id, kind, meta); share is set for AI labels only."""
    fid, meta = f["id"], json.loads(f["meta"] or "{}")
    filmed = _filmed(meta)  # only the date the camera recorded: file dates change when footage is copied
    tags = [("year", filmed)] if filmed else []

    frames = db.execute("SELECT image, emb FROM frames WHERE file_id=? ORDER BY t", (fid,)).fetchall()
    if frames:
        with Image.open(data / frames[0]["image"]) as im:  # frames are already turned upright
            w, h = im.size
        tags.append(("format", "vertical" if h > 1.1 * w else "horizontal" if w > 1.1 * h else "square"))

    lines = [t for r in db.execute("SELECT text, en FROM segments WHERE file_id=?", (fid,)) for t in r if t]
    if f["kind"] != "image" and not meta.get("quick"):
        tags.append(("sound", "talking" if lines else "no talking"))
    people = db.execute("SELECT COUNT(DISTINCT person_id) FROM faces WHERE file_id=?", (fid,)).fetchone()[0]
    if people:  # no "no people" tag: faces under coloured light or upside down are often missed
        tags.append(("people", "1 person" if people == 1 else "2+ people"))

    rules = {r["old"].lower(): r["new"] for r in db.execute("SELECT old, new FROM label_rules")}
    tags = [(k, rules.get(t.lower(), t), None) for k, t in tags]

    vectors = [store.from_blob(r["emb"]) for r in frames if r["emb"]]
    if vectors:
        embs = np.stack(vectors)
        ai_labels = vocab(db)
        for kind, unknown in UNKNOWN.items():
            pairs = tuple((r["name"], r["prompt"]) for r in ai_labels if r["kind"] == kind)
            if pairs:
                tags += [(kind, t, share) for t, share in _pick(embs, pairs + ((None, unknown),), kind)]
    return [(k, t, s) for k, t, s in tags if t]


def filmed_on(meta):
    """The day the camera recorded, on this computer's clock: QuickTime dates are UTC, EXIF dates already local."""
    when = meta.get("taken") or meta.get("created") or ""
    try:
        if when[4:5] == ":":  # EXIF '2026:08:24 14:52:35'
            return datetime.strptime(when[:10], "%Y:%m:%d").date()
        d = datetime.fromisoformat(when)
        return (d.astimezone() if d.tzinfo else d).date()
    except ValueError:
        return None


def _filmed(meta):
    """'Nov 2026', the month filmed."""
    d = filmed_on(meta)
    return f"{calendar.month_abbr[d.month]} {d.year}" if d else None


def vocab(db):
    """The AI labels as (name, kind, prompt) rows; starts as vocabulary.json."""
    if not db.execute("SELECT 1 FROM settings WHERE key='labels'").fetchone():
        db.executemany("INSERT INTO labels(name, kind, prompt) VALUES (?,?,?)",
                       [(n, k, p) for k, d in DEFAULTS.items() for n, p in d.items()])
        db.execute("INSERT INTO settings(key, value) VALUES ('labels', 'seeded')")
    return db.execute("SELECT name, kind, prompt FROM labels ORDER BY id").fetchall()


def is_ai(db, name):
    vocab(db)
    return db.execute("SELECT 1 FROM labels WHERE name=?", (name,)).fetchone() is not None


def rename(db, old, new):
    """Rename a label on every file, or merge it into a label that exists. Later index runs use the new name."""
    ai_label = is_ai(db, old)
    if old.lower() == new.lower():
        db.execute("UPDATE tags SET tag=? WHERE tag=?", (new, old))
    else:
        kind = db.execute("SELECT tag, kind FROM tags WHERE tag=? LIMIT 1", (new,)).fetchone()
        new = kind["tag"] if kind else new  # merging keeps the spelling of the label that's there
        db.execute("INSERT INTO tags(file_id, tag, kind, source, share) "
                   "SELECT file_id, ?, COALESCE(?, kind), source, share FROM tags WHERE tag=? "
                   "ON CONFLICT(file_id, tag) DO UPDATE SET source = CASE "
                   "WHEN tags.source = 'hidden' OR excluded.source = 'user' THEN excluded.source "
                   "ELSE tags.source END", (new, kind and kind["kind"], old))
        db.execute("DELETE FROM tags WHERE tag=?", (old,))
    if ai_label:
        db.execute("UPDATE labels SET name=? WHERE name=?", (new, old))
    _rule(db, old, new)


def drop(db, name):
    """Delete a label from every file, for good: index runs don't bring it back."""
    if is_ai(db, name):
        db.execute("DELETE FROM labels WHERE name=?", (name,))
    _rule(db, name, "")
    db.execute("DELETE FROM tags WHERE tag=?", (name,))


def _rule(db, old, new):
    db.execute("UPDATE label_rules SET new=? WHERE new=?", (new, old))
    db.execute("INSERT OR REPLACE INTO label_rules(old, new) VALUES (?, ?)", (old, new))


def teach(db, data, name, prompt, kind="about"):
    """Make `name` an AI label: every file that looks like `prompt` gets it, now and on later index runs.
    Teaching a label that exists replaces its description."""
    was = is_ai(db, name) and db.execute("SELECT kind FROM labels WHERE name=?", (name,)).fetchone()[0]
    db.execute("DELETE FROM labels WHERE name=?", (name,))
    db.execute("DELETE FROM label_rules WHERE old=?", (name,))
    db.execute("INSERT INTO labels(name, kind, prompt) VALUES (?,?,?)", (name, was or kind, prompt))
    tag_all(db, data)


def visible(db, fid):
    rows = db.execute("SELECT tag, kind, source, share FROM tags WHERE file_id=? AND source != 'hidden'", (fid,))
    return sorted((dict(r) for r in rows), key=lambda r: (KINDS.index(r["kind"]), -(r["share"] or 0), r["tag"].lower()))


def add(db, fid, tag):
    """Tag by hand. Re-adding an auto tag that was removed brings it back."""
    db.execute("INSERT INTO tags(file_id, tag, kind, source) VALUES (?, ?, 'custom', 'user') "
               "ON CONFLICT(file_id, tag) DO UPDATE SET source = "
               "CASE source WHEN 'hidden' THEN 'auto' ELSE source END", (fid, tag))


def remove(db, fid, tag):
    """Untag by hand. Auto tags are hidden, not deleted, so the next index run doesn't bring them back."""
    db.execute("DELETE FROM tags WHERE file_id=? AND tag=? AND source='user'", (fid, tag))
    db.execute("UPDATE tags SET source='hidden' WHERE file_id=? AND tag=? AND source='auto'", (fid, tag))


def tag_all(db, data, quick_only=False):
    """Recompute auto tags for every file. Hand-added tags stay; hand-removed ones stay hidden."""
    for f in db.execute("SELECT id, kind, meta FROM files").fetchall():
        if quick_only and not json.loads(f["meta"] or "{}").get("quick"):
            continue
        db.execute("DELETE FROM tags WHERE file_id=? AND source='auto'", (f["id"],))
        db.executemany("INSERT OR IGNORE INTO tags(file_id, tag, kind, source, share) VALUES (?,?,?,'auto',?)",
                       [(f["id"], tag, kind, share) for kind, tag, share in file_tags(db, data, f)])
        vision.apply(db, f["id"])
    db.commit()
