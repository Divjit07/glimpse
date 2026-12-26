"""SQLite index: files, sampled frames (CLIP vectors), transcript segments, faces, people."""
import sqlite3
from pathlib import Path

import numpy as np

DATA = Path(__file__).parent / "data-general"

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
  mtime REAL, size INTEGER, duration REAL, meta TEXT, indexed_at REAL);
CREATE TABLE IF NOT EXISTS frames(
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  t REAL NOT NULL, image TEXT NOT NULL, emb BLOB);
CREATE TABLE IF NOT EXISTS segments(
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  start REAL, stop REAL, text TEXT, en TEXT);  -- en: English, for speech in other languages
CREATE TABLE IF NOT EXISTS vision(
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  frame_id INTEGER PRIMARY KEY REFERENCES frames(id) ON DELETE CASCADE,
  t REAL NOT NULL, model TEXT NOT NULL, fingerprint TEXT NOT NULL,
  caption TEXT NOT NULL, tags TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS vision_file ON vision(file_id);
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
CREATE INDEX IF NOT EXISTS tags_tag ON tags(tag);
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
    return db


def to_blob(vec):
    return np.asarray(vec, dtype=np.float32).tobytes()


def from_blob(blob):
    return np.frombuffer(blob, dtype=np.float32)
