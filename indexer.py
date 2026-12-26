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
import checks
import media
import store
import tagger
import takes


def file_dir(data, fid):
    return data / "files" / str(fid)


def media_paths(root):
    for dirpath, dirnames, filenames in os.walk(root):  # unreadable folders are skipped silently
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            p = Path(dirpath) / name
            if not name.startswith(".") and media.kind_of(p):
                yield p


def scan(folder, data=store.DATA, log=print):
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Not a folder: {root}")
    db = store.connect(data)
    refresh_vectors(db, data, log)
    refresh_speech(db, data, log)
    paths = sorted(media_paths(root))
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
        row = db.execute("SELECT id, mtime, size FROM files WHERE path=?", (str(p),)).fetchone()
        if row and row["mtime"] == st.st_mtime and row["size"] == st.st_size:
            continue
        if row:
            remove(db, data, row["id"])
        log(f"[{n}/{len(paths)}] {p.name}")
        started = time.time()
        try:
            index_file(db, data, p, st)
            db.commit()
            done += 1
            log(f"         done in {time.time() - started:.1f}s")
        except Exception as e:  # one unreadable file must not stop the whole scan
            db.rollback()
            log(f"         skipped: {e}")
    translate_missing(db, log)
    assign_people(db)
    db.commit()
    tagger.tag_all(db, data)
    takes.build_missing(db, data)
    checks.look_missing(db, data, log)  # eyes on the lens, faces sharp, words clear: each take's verdict
    checks.speech_missing(db, data, log)
    checks.score_takes(db, data)
    takes.cut_good(db, data, say=log)  # takes you can use as their own full-quality clips
    total = db.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    log(f"Indexed {done} new or changed files. {total} files in the library.")
    db.close()


def refresh_vectors(db, data, log=print):
    """Re-embed saved frames if they were made by another search model: vectors of two models don't compare."""
    row = db.execute("SELECT value FROM settings WHERE key='clip'").fetchone()
    if row and row[0] == ai.CLIP_ID:
        return
    frames = db.execute("SELECT id, image FROM frames").fetchall()
    if frames:
        log(f"Updating {len(frames)} frames for the search model {ai.CLIP_ID}...")
        embs = ai.embed_images([data / f["image"] for f in frames])
        db.executemany("UPDATE frames SET emb=? WHERE id=?",
                       [(store.to_blob(e), f["id"]) for e, f in zip(embs, frames)])
    db.execute("INSERT OR REPLACE INTO settings VALUES ('clip', ?)", (ai.CLIP_ID,))
    db.commit()


def transcribe(db, data, fid, path):
    """Clean the speech (kept as voice.flac, for the edit) and write its transcript; returns the language."""
    voice = media.clean_voice(path, file_dir(data, fid) / "voice.flac")
    lines, lang = ai.transcribe(voice)
    db.execute("DELETE FROM segments WHERE file_id=?", (fid,))
    db.executemany("INSERT INTO segments(file_id, start, stop, text, conf) VALUES (?,?,?,?,?)",
                   [(fid, *line) for line in lines])
    return lang


def refresh_speech(db, data, log=print):
    """Transcribe every file again when the speech model changed, and re-cut its automatic takes."""
    row = db.execute("SELECT value FROM settings WHERE key='speech'").fetchone()
    if row and row[0] == ai.SPEECH_ID:
        return
    files = db.execute("SELECT id, path, meta FROM files WHERE kind IN ('video', 'audio')").fetchall()
    for n, f in enumerate(files, 1):
        meta = json.loads(f["meta"] or "{}")
        if not meta.get("audio_codec") or not Path(f["path"]).exists():
            continue
        log(f"[{n}/{len(files)}] transcribing {Path(f['path']).name} again ({ai.SPEECH_ID})")
        file_dir(data, f["id"]).mkdir(parents=True, exist_ok=True)
        meta["language"] = transcribe(db, data, f["id"], f["path"])
        db.execute("UPDATE files SET meta=? WHERE id=?", (json.dumps(meta), f["id"]))
        takes.build(db, data, f["id"])  # reviewed takes stay; reload their shot log to re-cut around them
        db.commit()
    db.execute("INSERT OR REPLACE INTO settings VALUES ('speech', ?)", (ai.SPEECH_ID,))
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


def index_file(db, data, path, st):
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

        embs = ai.embed_images([f for _, f in frames])
        db.executemany("INSERT INTO frames(file_id, t, image, emb) VALUES (?,?,?,?)",
                       [(fid, t, rel(data, f), store.to_blob(e)) for (t, f), e in zip(frames, embs)])

        if kind in ("video", "audio") and meta.get("audio_codec"):
            meta["language"] = transcribe(db, data, fid, path)

        for i, (t, f) in enumerate(frames):
            for crop, emb in ai.find_faces(f, d / f"face{i}_"):
                db.execute("INSERT INTO faces(file_id, t, crop, emb) VALUES (?,?,?,?)",
                           (fid, t, rel(data, crop), store.to_blob(emb)))

        db.execute("UPDATE files SET kind=?, duration=?, meta=? WHERE id=?",
                   (kind, meta.get("duration"), json.dumps(meta), fid))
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
