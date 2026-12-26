"""SQLite index: files, sampled frames (CLIP vectors), transcript segments, faces, people."""
import sqlite3
from pathlib import Path

import numpy as np

DATA = Path(__file__).parent / "data"

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
  mtime REAL, size INTEGER, duration REAL, meta TEXT, indexed_at REAL);
CREATE TABLE IF NOT EXISTS frames(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  t REAL NOT NULL, image TEXT NOT NULL, emb BLOB);
CREATE TABLE IF NOT EXISTS segments(
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  start REAL, stop REAL, text TEXT, en TEXT,  -- en: English, for speech in other languages
  conf REAL);  -- how sure the speech model is of the words, 0-1
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS faces(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  t REAL, crop TEXT, emb BLOB, person_id INTEGER REFERENCES people(id));
CREATE TABLE IF NOT EXISTS tags(
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  tag TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL,
  source TEXT NOT NULL,  -- auto, user, or hidden (an auto tag removed by hand)
  share REAL,            -- AI labels: the share of the file's frames that show it
  PRIMARY KEY (file_id, tag));
CREATE TABLE IF NOT EXISTS labels(  -- AI labels: a file whose frames look like the prompt gets the name
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL, prompt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS label_rules(  -- automatic labels renamed by hand ('' = deleted everywhere)
  old TEXT PRIMARY KEY COLLATE NOCASE, new TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS takes(  -- each file split into pickable stretches (takes.py)
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  start REAL NOT NULL, stop REAL NOT NULL, kind TEXT NOT NULL,  -- A: someone in frame talking; B: the rest
  about TEXT, notes TEXT, usable INTEGER, best INTEGER DEFAULT 0,  -- usable: 1, 0, or NULL (not checked)
  source TEXT NOT NULL,  -- auto, or review (a loaded shot log)
  thumb TEXT, said TEXT, labels TEXT,
  eyes REAL, focus REAL, clear REAL,  -- checks.py, 0-1: everyone looking at the lens, faces sharp, words clear
  heard INTEGER,  -- the sound: 0 not clear enough to use, else NULL (usable is the picture)
  mark INTEGER, why TEXT);  -- the user's own call (1 good, 0 bad) and why: eyes, focus, sound, other
CREATE TABLE IF NOT EXISTS looks(  -- the faces in each second of a video (checks.py), as JSON
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE, t REAL NOT NULL, faces TEXT NOT NULL,
  PRIMARY KEY (file_id, t));
CREATE INDEX IF NOT EXISTS tags_tag ON tags(tag);
CREATE INDEX IF NOT EXISTS takes_file ON takes(file_id);
CREATE INDEX IF NOT EXISTS frames_file ON frames(file_id);
CREATE INDEX IF NOT EXISTS segments_file ON segments(file_id);
CREATE INDEX IF NOT EXISTS faces_file ON faces(file_id);
CREATE INDEX IF NOT EXISTS faces_person ON faces(person_id);
"""


def connect(data=DATA):
    data.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(data / "glimpse.db", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")  # the app can search while an index run writes
    db.executescript(SCHEMA)
    if "en" not in {r[1] for r in db.execute("PRAGMA table_info(segments)")}:  # libraries made before translation
        db.execute("ALTER TABLE segments ADD COLUMN en TEXT")
    if "share" not in {r[1] for r in db.execute("PRAGMA table_info(tags)")}:  # libraries made before label shares
        db.execute("ALTER TABLE tags ADD COLUMN share REAL")
    if "conf" not in {r[1] for r in db.execute("PRAGMA table_info(segments)")}:
        db.execute("ALTER TABLE segments ADD COLUMN conf REAL")
    have = {r[1] for r in db.execute("PRAGMA table_info(takes)")}
    for col, kind in (("eyes", "REAL"), ("focus", "REAL"), ("clear", "REAL"), ("heard", "INTEGER"),
                      ("mark", "INTEGER"), ("why", "TEXT")):
        if col not in have:
            db.execute(f"ALTER TABLE takes ADD COLUMN {col} {kind}")
    if "heard" not in have:  # takes vetoed only for their sound keep their picture: usable under a voiceover
        db.execute("UPDATE takes SET usable=NULL, heard=0 WHERE usable=0 AND (notes LIKE '%picture works%' "
                   "OR notes IN ('sound too faint', 'sound cuts out (mic dropouts)'))")
        db.execute("UPDATE takes SET heard=NULL WHERE heard=0 AND notes LIKE ?", (f"%{UNSURE}%",))
        db.commit()
    return db


UNSURE = "listen before ruling it out"  # a reviewer's note that they weren't sure of the sound: the measurement decides


def data_of(db):
    """The library folder a connection belongs to (each client has its own)."""
    return Path(db.execute("PRAGMA database_list").fetchone()[2]).parent


def to_blob(vec):
    return np.asarray(vec, dtype=np.float32).tobytes()


def from_blob(blob):
    return np.frombuffer(blob, dtype=np.float32)
