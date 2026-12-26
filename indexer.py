"""Walk a folder and index every media file: preview frames, CLIP vectors, transcript, faces.

Re-running is incremental: unchanged files are skipped, changed files are redone,
files that disappeared from the folder are dropped from the index.
"""
import json
import os
import shutil
import time
from pathlib import Path

import ai
import media
import store
import tagger


def file_dir(data, fid):
    return data / "files" / str(fid)


def media_paths(root):
    for dirpath, dirnames, filenames in os.walk(root):  # unreadable folders are skipped silently
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            p = Path(dirpath) / name
            if not name.startswith(".") and media.kind_of(p):
                yield p


def scan(folder, data=store.DATA, log=print, quick=False):
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Not a folder: {root}")
    db = store.connect(data)
    if root == data.resolve() or data.resolve() in root.parents:
        raise SystemExit("Choose a source folder outside the generated library")
    if not quick:
        refresh_vectors(db, data, log)
    paths = sorted(p for p in media_paths(root) if data.resolve() not in p.parents)
    seen = {str(p) for p in paths}
    prefix = str(root) + os.sep
    for row in db.execute("SELECT id, path FROM files").fetchall():
        if row["path"].startswith(prefix) and row["path"] not in seen:
            remove(db, data, row["id"])
            log(f"removed  {row['path']}")
    db.commit()

    done = 0
    for n, p in enumerate(paths, 1):
        st = p.stat()
        row = db.execute("SELECT id, mtime, size, meta FROM files WHERE path=?", (str(p),)).fetchone()
        if row and row["mtime"] == st.st_mtime and row["size"] == st.st_size:
            if quick or not json.loads(row["meta"] or "{}").get("quick"):
                continue
        # Stage a replacement under a fresh ID. A failed decode must leave the old
        # previews, corrections and file record available after rollback.
        log(f"[{n}/{len(paths)}] {p.name}")
        started = time.time()
        try:
            if row:
                db.execute("UPDATE files SET path=? WHERE id=?", (f"staging:{row['id']}", row["id"]))
            new_id = index_file(db, data, p, st, quick)
            if row:
                db.execute("INSERT INTO tags SELECT ?,tag,kind,source,share FROM tags "
                           "WHERE file_id=? AND source IN ('user','hidden')", (new_id,row["id"]))
                db.execute("DELETE FROM files WHERE id=?", (row["id"],))
            db.commit()
            if row:
                shutil.rmtree(file_dir(data, row["id"]), ignore_errors=True)
            done += 1
            log(f"         done in {time.time() - started:.1f}s")
        except Exception as e:  # one unreadable file must not stop the whole scan
            db.rollback()
            log(f"         skipped: {e}")
    if not quick:
        translate_missing(db, log)
    assign_people(db)
    db.commit()
    tagger.tag_all(db, data, quick_only=quick)
    total = db.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    log(f"Indexed {done} new or changed files. {total} files in the library.")
    db.close()


def refresh_vectors(db, data, log=print):
    """Re-embed saved frames if they were made by another search model: vectors of two models don't compare."""
    row = db.execute("SELECT value FROM settings WHERE key='clip'").fetchone()
    if row and row[0] == ai.CLIP_ID:
        return
    frames = db.execute("SELECT id, image FROM frames WHERE emb IS NOT NULL").fetchall()
    if frames:
        log(f"Updating {len(frames)} frames for the search model {ai.CLIP_ID}...")
        embs = ai.embed_images([data / f["image"] for f in frames])
        db.executemany("UPDATE frames SET emb=? WHERE id=?",
                       [(store.to_blob(e), f["id"]) for e, f in zip(embs, frames)])
    db.execute("INSERT OR REPLACE INTO settings VALUES ('clip', ?)", (ai.CLIP_ID,))
    db.commit()


def translate_missing(db, log=print):
    """Add English to transcript lines in other languages: new files and ones indexed before translation."""
    lang = "json_extract(f.meta, '$.language')"
    todo = db.execute(f"SELECT f.id, f.path, {lang} AS lang FROM files f WHERE {lang} != 'en' AND EXISTS "
                      "(SELECT 1 FROM segments s WHERE s.file_id = f.id AND s.en IS NULL)").fetchall()
    for f in todo:
        segs = db.execute("SELECT rowid, text FROM segments WHERE file_id=?", (f["id"],)).fetchall()
        try:
            en = ai.translate([s["text"] for s in segs], f["lang"])
        except Exception as e:  # e.g. offline on first use: retried on the next index run
            log(f"no English yet for {Path(f['path']).name}: {e}")
            continue
        db.executemany("UPDATE segments SET en=? WHERE rowid=?", [(e, s["rowid"]) for e, s in zip(en, segs)])
        db.commit()
        log(f"translated {Path(f['path']).name} to English")


def remove(db, data, fid):
    db.execute("DELETE FROM files WHERE id=?", (fid,))
    shutil.rmtree(file_dir(data, fid), ignore_errors=True)


def index_file(db, data, path, st, quick=False):
    kind = media.kind_of(path)
    fid = db.execute("INSERT INTO files(path, kind, mtime, size, indexed_at) VALUES (?,?,?,?,?)",
                     (str(path), kind, st.st_mtime, st.st_size, time.time())).lastrowid
    d = file_dir(data, fid)
    shutil.rmtree(d, ignore_errors=True)  # ids can be reused after a delete
    d.mkdir(parents=True)
    try:
        meta = media.image_info(path) if kind == "image" else media.probe(path)
        if kind == "video" and not meta["video_codec"]:
            kind = "audio"  # e.g. an .mp4 that only holds sound

        frames = []  # (seconds, jpg path)
        if kind == "image":
            media.image_frame(path, d / "f0.jpg")
            frames = [(0.0, d / "f0.jpg")]
        elif kind == "video":
            for i, t in enumerate(media.frame_times(meta["duration"])):
                if media.grab_frame(path, t, d / f"f{i}.jpg"):
                    frames.append((t, d / f"f{i}.jpg"))
            if media.needs_proxy(path, meta):
                media.make_proxy(path, d / "proxy.mp4")

        if quick:
            meta["quick"] = True
        embs = [None] * len(frames) if quick or not frames else ai.embed_images([f for _, f in frames])
        db.executemany("INSERT INTO frames(file_id, t, image, emb) VALUES (?,?,?,?)",
                       [(fid, t, rel(data, f), None if e is None else store.to_blob(e)) for (t, f), e in zip(frames, embs)])

        if not quick and kind in ("video", "audio") and meta.get("audio_codec"):
            segments, meta["language"] = ai.transcribe(media.load_audio(path))
            db.executemany("INSERT INTO segments(file_id, start, stop, text) VALUES (?,?,?,?)",
                           [(fid, a, b, text) for a, b, text in segments])

        for i, (t, f) in enumerate([] if quick else frames):
            for crop, emb in ai.find_faces(f, d / f"face{i}_"):
                db.execute("INSERT INTO faces(file_id, t, crop, emb) VALUES (?,?,?,?)",
                           (fid, t, rel(data, crop), store.to_blob(emb)))

        db.execute("UPDATE files SET kind=?, duration=?, meta=? WHERE id=?",
                   (kind, meta.get("duration"), json.dumps(meta), fid))
        return fid
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise


def rel(data, path):
    return Path(path).relative_to(data).as_posix()


def assign_people(db):
    """Group new faces into people. Faces that already have a person keep it."""
    sums = {}
    for r in db.execute("SELECT person_id, emb FROM faces WHERE person_id IS NOT NULL"):
        sums[r["person_id"]] = sums.get(r["person_id"], 0) + store.from_blob(r["emb"])
    ids = list(sums)
    new = db.execute("SELECT id, emb FROM faces WHERE person_id IS NULL").fetchall()
    labels, all_sums = ai.cluster([store.from_blob(r["emb"]) for r in new], [sums[i] for i in ids])
    for _ in range(len(ids), len(all_sums)):
        ids.append(db.execute("INSERT INTO people(name) VALUES (NULL)").lastrowid)
    db.executemany("UPDATE faces SET person_id=? WHERE id=?",
                   [(ids[label], r["id"]) for label, r in zip(labels, new)])
    db.execute("DELETE FROM people WHERE name IS NULL AND id NOT IN "
               "(SELECT DISTINCT person_id FROM faces WHERE person_id IS NOT NULL)")
