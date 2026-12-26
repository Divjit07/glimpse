"""Self-checks for the parts with real logic: face grouping, frame sampling, search ranking,
re-embedding after a search-model change, English translations, tags.

Run: uv run python test_glimpse.py   (no AI models needed; CLIP is faked)
"""
import asyncio
import json
import os
import tempfile
from contextlib import closing
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

import ai
import indexer
import media
import projects
import search
import store
import tagger


def unit(v):
    v = np.asarray(v, np.float32)
    return v / np.linalg.norm(v)


def test_cluster_groups_people_and_keeps_existing_ones():
    rng = np.random.default_rng(0)
    a, b = unit(rng.normal(size=128)), unit(rng.normal(size=128))
    near = lambda c: unit(c + rng.normal(scale=0.05, size=128))
    labels, sums = ai.cluster([near(a) for _ in range(5)] + [near(b) for _ in range(5)], [])
    assert len(set(labels[:5])) == 1 and len(set(labels[5:])) == 1 and labels[0] != labels[5], labels
    later, sums2 = ai.cluster([near(b)], sums)
    assert later == [labels[5]] and len(sums2) == 2, (later, len(sums2))


def test_frame_times_stay_inside_the_clip():
    assert media.frame_times(None) == [0.0]
    assert media.frame_times(1.0) == [0.5]
    ts = media.frame_times(3600)
    assert len(ts) == media.MAX_FRAMES and 0 < ts[0] < ts[-1] < 3600


def test_search_ranking():
    with tempfile.TemporaryDirectory() as tmp:
        db = store.connect(Path(tmp))
        beach, dog, talk = unit([1, 0, 0]), unit([0, 1, 0]), unit([0, 0, 1])
        for i, (path, kind, emb) in enumerate(
                [("/m/beach.jpg", "image", beach), ("/m/dog.mp4", "video", dog),
                 ("/m/interview.mov", "video", talk)], 1):
            db.execute("INSERT INTO files(id, path, kind, mtime) VALUES (?,?,?,?)", (i, path, kind, i))
            db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (?,?,?,?)",
                       (i, 1.0, f"files/{i}/f0.jpg", store.to_blob(emb)))
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (3, 3, 5, 'hello and welcome')")
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (3, 12.5, 15, 'we gave the customer a full refund')")
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 2, 4, 'the customer was happy')")
        db.execute("INSERT INTO people(id, name) VALUES (7, 'Sam')")
        db.execute("INSERT INTO faces(file_id, t, person_id) VALUES (2, 1.0, 7)")
        # real CLIP text-to-image similarity tops out around 0.3-0.4, never 1.0
        fake_clip = lambda text: 0.35 * (beach if "beach" in text else dog)

        assert search.search(db, "sunny beach", embed=fake_clip)[0]["name"] == "beach.jpg"

        # words in any order; the line with every word outranks one with half of them
        ranked = search.search(db, "where they talk about refunds for the customer", embed=fake_clip)
        assert ranked[0]["name"] == "interview.mov" and ranked[0]["t"] == 12.5, ranked[0]
        assert ranked[0]["snippet"] == "we gave the customer a full refund"
        assert [r["name"] for r in ranked].index("beach.jpg") == 1 and "said" in ranked[1]["why"]
        assert search.search(db, "50%", embed=fake_clip)[0]["why"] == []  # % is not a wildcard

        named = search.search(db, "my dog videos", embed=fake_clip)  # "dog" is in the file name
        assert "name" in next(r for r in named if r["name"] == "dog.mp4")["why"]

        only_sam = search.search(db, "sam at the beach", embed=fake_clip)
        assert [r["name"] for r in only_sam] == ["dog.mp4"], only_sam

        assert [r["name"] for r in search.search(db, "")] == ["interview.mov", "dog.mp4", "beach.jpg"]
        db.close()


def test_vectors_are_redone_when_the_search_model_changes():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        db.execute("INSERT INTO files(id, path, kind) VALUES (1, '/m/a.jpg', 'image')")
        db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (1, 0, 'files/1/f0.jpg', ?)",
                   (store.to_blob(unit([1, 0])),))
        calls, real = [], ai.embed_images
        ai.embed_images = lambda paths: calls.append(paths) or np.stack([unit([0, 1])] * len(paths))
        try:
            indexer.refresh_vectors(db, data, log=lambda *_: None)
            indexer.refresh_vectors(db, data, log=lambda *_: None)  # already current: no work
        finally:
            ai.embed_images = real
        assert calls == [[data / "files/1/f0.jpg"]], calls
        assert np.allclose(store.from_blob(db.execute("SELECT emb FROM frames").fetchone()[0]), unit([0, 1]))
        db.close()


def test_english_translation_is_added_and_searchable():
    with tempfile.TemporaryDirectory() as tmp:
        db = store.connect(Path(tmp))
        db.execute("""INSERT INTO files(id, path, kind, meta) VALUES (1, '/m/ru.mp4', 'video', '{"language": "ru"}')""")
        db.execute("""INSERT INTO files(id, path, kind, meta) VALUES (2, '/m/en.mp4', 'video', '{"language": "en"}')""")
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 8, 10, 'Нам надо увеличить интенсивность')")
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (2, 1, 2, 'hello there')")
        real = ai.translate
        ai.translate = lambda lines, lang: [f"[{lang}] we need to increase the intensity" for _ in lines]
        try:
            indexer.translate_missing(db, log=lambda *_: None)
            indexer.translate_missing(db, log=lambda *_: None)  # nothing left: no second call needed
        finally:
            ai.translate = real
        assert [r[0] for r in db.execute("SELECT en FROM segments ORDER BY file_id")] == \
            ["[ru] we need to increase the intensity", None]  # English speech is not translated
        hit = search.search(db, "increase the intensity", embed=lambda text: np.zeros(3, np.float32))
        assert hit[0]["name"] == "ru.mp4" and "increase" in hit[0]["snippet"], hit
        db.close()


def test_tags_are_auto_made_editable_and_searchable():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        db.execute("INSERT INTO settings VALUES ('niche', 'spa')")  # spa labels, massage among them
        (data / "files/1").mkdir(parents=True)
        Image.new("RGB", (90, 160)).save(data / "files/1/f0.jpg")  # a vertical frame
        massage, other = unit([1, 0, 0]), unit([0, 0, 1])
        db.execute("""INSERT INTO files(id, path, kind, meta) VALUES
                      (1, '/m/a.mov', 'video', '{"created": "2024-05-01T10:00:00Z", "language": "en"}')""")
        db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (1, 1, 'files/1/f0.jpg', ?)",
                   (store.to_blob(massage),))
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 0, 2, 'Book now and get 20% off')")
        db.execute("INSERT INTO files(id, path, kind, meta) VALUES (2, '/m/b.jpg', 'image', '{}')")
        real = ai.embed_text
        ai.embed_text = lambda prompt: massage if "massag" in prompt else other
        tagger._labels.cache_clear()
        try:
            tagger.tag_all(db, data)
            names = lambda fid: [t["tag"] for t in tagger.visible(db, fid)]
            assert names(1) == ["offer", "massage", "vertical", "talking", "May 2024"], names(1)  # the month it was filmed
            assert names(2) == [], names(2)  # an image with no date or frames gets nothing made up

            tagger.remove(db, 1, "massage")
            tagger.add(db, 1, "hero shot")
            tagger.tag_all(db, data)  # a later index run keeps hand edits
            assert names(1) == ["hero shot", "offer", "vertical", "talking", "May 2024"], names(1)
            tagger.add(db, 1, "Massage")  # re-adding a removed auto tag brings it back (any case)
            assert "massage" in names(1), names(1)
        finally:
            ai.embed_text = real
            tagger._labels.cache_clear()

        zero = lambda text: np.zeros(3, np.float32)
        offers = search.search(db, "", tag="offer")
        assert [r["name"] for r in offers] == ["a.mov"] and offers[0]["offer"] == "Book now and get 20% off", offers
        hit = search.search(db, "hero shot", embed=zero)[0]
        assert hit["name"] == "a.mov" and "tag" in hit["why"] and "hero shot" in [t["tag"] for t in hit["tags"]], hit
        db.close()


def test_labels_rename_merge_delete_everywhere_and_new_ai_labels():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        db.execute("INSERT INTO settings VALUES ('niche', 'spa')")
        massage, gift, other = unit([1, 0, 0]), unit([0, 1, 0]), unit([0, 0, 1])
        for fid, emb in ((1, massage), (2, gift)):
            (data / f"files/{fid}").mkdir(parents=True)
            Image.new("RGB", (90, 160)).save(data / f"files/{fid}/f0.jpg")
            db.execute("INSERT INTO files(id, path, kind, meta) VALUES (?, ?, 'video', '{}')", (fid, f"/m/{fid}.mov"))
            db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (?, 1, ?, ?)",
                       (fid, f"files/{fid}/f0.jpg", store.to_blob(emb)))
        real = ai.embed_text
        ai.embed_text = lambda p: massage if "massag" in p else gift if "gift" in p else other
        tagger._labels.cache_clear()
        names = lambda fid: {t["tag"] for t in tagger.visible(db, fid)}
        try:
            tagger.tag_all(db, data)
            assert {"massage", "vertical", "no talking"} <= names(1), names(1)

            tagger.rename(db, "massage", "Massage therapy")  # an AI label
            tagger.rename(db, "vertical", "9:16")            # a fact label
            tagger.add(db, 1, "hero")
            tagger.add(db, 2, "Hero shot")
            tagger.rename(db, "hero", "hero shot")           # merge into an existing label
            tagger.drop(db, "no talking")
            tagger.tag_all(db, data)  # a later index run keeps all of it
            assert names(1) == {"Massage therapy", "9:16", "Hero shot"}, names(1)
            assert names(2) == {"9:16", "Hero shot"}, names(2)

            tagger.teach(db, data, "gift card", "a gift card in a hand")  # a new AI label tags files at once
            assert "gift card" in names(2) and "gift card" not in names(1), (names(1), names(2))
            tagger.rename(db, "gift card", "Gift card")  # a change of case only
            tagger.tag_all(db, data)
            assert "Gift card" in names(2), names(2)
        finally:
            ai.embed_text = real
            tagger._labels.cache_clear()
        db.close()



def test_specs_are_the_files_own_upright_and_readable():
    # an iPhone clip stored sideways (3840x2160 plus a rotation flag) that plays vertical, at a variable frame rate
    phone = {"width": 3840, "height": 2160, "fps": "99600/2173", "video_codec": "hevc", "audio_codec": "aac",
             "created": "2026-11-27T12:02:56.000000Z"}
    s = search.specs(phone, (90, 160))
    assert (s["width"], s["height"], s["rate"], s["codec"], s["audio"]) == (2160, 3840, "≈46 fps", "HEVC", True), s
    assert s["filmed"] == "2026-11-27", s
    s = search.specs({"width": 1920, "height": 1080, "fps": "30000/1001", "video_codec": "h264"}, (160, 90))
    assert (s["width"], s["height"], s["rate"], s["codec"], s["audio"], s["filmed"]) == \
        (1920, 1080, "29.97 fps", "H.264", False, None), s
    s = search.specs({"width": 3072, "height": 4080, "taken": "2026:08:24 14:52:35", "camera": "Pixel 10 Pro XL"}, (None, None))
    assert (s["width"], s["height"], s["rate"], s["camera"], s["filmed"]) == (3072, 4080, None, "Pixel 10 Pro XL", "2026-08-24"), s
    assert tagger._filmed(phone) == "Nov 2026" and tagger._filmed({"taken": "2026:08:24 14:52:35"}) == "Aug 2026"



def test_face_models_download_once_and_never_half():
    import urllib.request
    calls, real_dir, real_get = [], ai.MODELS, urllib.request.urlretrieve
    def fake_get(url, to):
        calls.append(url)
        Path(to).write_bytes(b"onnx")
    with tempfile.TemporaryDirectory() as tmp:
        ai.MODELS, urllib.request.urlretrieve = Path(tmp) / "models", fake_get
        try:
            name = "face_detection_yunet_2023mar.onnx"
            path = ai.model_file(name)
            assert Path(path).read_bytes() == b"onnx" and not Path(path + ".part").exists()
            assert calls == [f"{ai.ZOO}/face_detection_yunet/{name}"], calls
            ai.model_file(name)
            assert len(calls) == 1, "a model on disk is not fetched again"
        finally:
            ai.MODELS, urllib.request.urlretrieve = real_dir, real_get


def test_each_client_has_its_own_library_and_starting_labels():
    with tempfile.TemporaryDirectory() as tmp:
        real = projects.LIBS, projects.HOME, store.DATA
        projects.LIBS, projects.HOME, store.DATA = Path(tmp) / "data/projects", Path(tmp) / "Glimpse", Path(tmp) / "data"
        try:
            spa, cafe = projects.create("Acme Spa", "Spa"), projects.create("  River  Cafe ", "restaurant")
            assert (spa["slug"], cafe["slug"], cafe["name"]) == ("acme-spa", "river-cafe", "River Cafe")
            assert spa["raw"] == Path(tmp) / "Glimpse/Acme Spa/raw" and spa["data"] != cafe["data"]
            assert [p["slug"] for p in projects.everyone()] == ["acme-spa", "river-cafe"]
            with closing(store.connect(spa["data"])) as a, closing(store.connect(cafe["data"])) as b:
                spa_labels, cafe_labels = {r["name"] for r in tagger.vocab(a)}, {r["name"] for r in tagger.vocab(b)}
                assert store.data_of(a).resolve() == spa["data"].resolve()
            assert "massage" in spa_labels and "talking to camera" not in spa_labels, spa_labels
            assert "talking to camera" in cafe_labels and "massage" not in cafe_labels, cafe_labels
            for bad in ("", "Spa", "acme spa!"):  # no name, and names that clash once made a folder
                try:
                    projects.create(bad)
                    assert bad == "Spa", f"{bad!r} should be refused"
                except ValueError:
                    pass
            assert projects.get("../etc") is None and projects.get(projects.LEGACY) is None  # no old library here
            assert projects.pick("acme-spa")["name"] == "Acme Spa"
        finally:
            projects.LIBS, projects.HOME, store.DATA = real


def test_uploads_land_safely_and_never_half():
    with tempfile.TemporaryDirectory() as tmp:
        p = {"raw": Path(tmp) / "raw", "brand": Path(tmp) / "brand-kit"}
        day = date.today().isoformat()

        async def chunks(*parts):
            for c in parts:
                yield c

        path, already = projects.destination(p, "raw", "Shoot/IMG_1.MOV", 6)
        assert path == p["raw"] / day / "Shoot/IMG_1.MOV" and not already
        assert asyncio.run(projects.save(path, chunks(b"abc", b"def"), 6)) == 6 and path.read_bytes() == b"abcdef"
        assert projects.destination(p, "raw", "Shoot/IMG_1.MOV", 6) == (path, True)  # same file again: skipped
        other, _ = projects.destination(p, "raw", "Shoot/IMG_1.MOV", 9)  # same name, different file: both kept
        assert other.name == "IMG_1 (2).MOV", other
        try:
            asyncio.run(projects.save(other, chunks(b"abc"), 9))
            raise AssertionError("a short upload must fail")
        except ValueError:
            assert not other.exists() and not list(other.parent.glob("*.part"))
        assert projects.destination(p, "brand", "Guide.pdf", 1)[0] == p["brand"] / "Guide.pdf"
        for kind, rel in (("raw", "../x.mov"), ("raw", "/etc/x.mov"), ("raw", ".hidden.mov"), ("raw", "notes.pdf"),
                          ("brand", "movie.mov"), ("other", "a.pdf")):
            try:
                projects.destination(p, kind, rel, 1)
                raise AssertionError(f"{kind} {rel} should be refused")
            except ValueError:
                pass


def test_only_this_macs_pages_can_use_glimpse():
    assert projects.is_local("127.0.0.1:8765") and projects.is_local("localhost:8765", "http://localhost:8765")
    assert projects.is_local("[::1]:8765")
    assert not projects.is_local("evil.example:8765")  # DNS rebinding: a foreign name pointed at this Mac
    assert not projects.is_local("127.0.0.1:8765", "https://evil.example")  # another site posting to Glimpse
    assert not projects.is_local(None)


def test_speech_is_transcribed_again_when_the_speech_model_changes():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        clip = data / "a.mov"
        clip.write_bytes(b"x")
        db.execute("INSERT INTO files(id, path, kind, mtime, duration, meta) VALUES (1, ?, 'video', 1, 20, ?)",
                   (str(clip), json.dumps({"audio_codec": "aac"})))
        db.execute("INSERT INTO files(id, path, kind, mtime, duration, meta) VALUES (2, '/gone.mov', 'video', 1, 9, ?)",
                   (json.dumps({"audio_codec": "aac"}),))  # moved away: skipped, not an error
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 0, 5, 'old words')")
        cleaned, real = [], (media.clean_voice, ai.transcribe)
        media.clean_voice = lambda path, out: cleaned.append(Path(path)) or out
        ai.transcribe = lambda path: ([(1.0, 4.0, "new words", 0.93)], "en")
        try:
            indexer.refresh_speech(db, data, log=lambda *a: None)
            indexer.refresh_speech(db, data, log=lambda *a: None)  # same speech model now: nothing to do
        finally:
            media.clean_voice, ai.transcribe = real
        assert cleaned == [clip]
        assert [tuple(r) for r in db.execute("SELECT start, stop, text, conf FROM segments")] == [(1.0, 4.0, "new words", 0.93)]
        assert json.loads(db.execute("SELECT meta FROM files WHERE id=1").fetchone()[0])["language"] == "en"


def test_takes_with_dropouts_or_faint_sound_are_sorted_out():
    import takes, wave
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        t = np.arange(16000 * 30) / 16000
        tone = np.sin(2 * np.pi * 300 * t)
        level = np.where(t < 10, 0.1, np.where(t < 20, 0.1 * (np.floor(t * 2) % 2 == 0), 0.003))
        with wave.open(str(data / "talk.wav"), "wb") as w:  # clear 0-10 s; mic cutting out 10-20 s; far away 20-30 s
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes((tone * level * 32767).astype("<i2").tobytes())
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, ?, 'video', 1, 30)", (str(data / "talk.wav"),))
        for a, b in ((0.5, 9.5), (10.5, 19.5), (20.5, 29.5)):
            db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, ?, ?, 'words')", (a, b))
            db.execute("INSERT INTO faces(file_id, t) VALUES (1, ?)", (a + 4,))
        takes.build(db, data, 1)
        rows = db.execute("SELECT start, stop, kind, usable, heard, notes FROM takes ORDER BY start").fetchall()
        # bad sound is a sound problem, not a picture one: the take can still go under a voiceover
        assert [tuple(r) for r in rows] == [(0, 10.5, "A", None, None, None),
                                            (10.5, 20.5, "A", None, 0, "sound cuts out (mic dropouts)"),
                                            (20.5, 30, "A", None, 0, "sound too faint")], [tuple(r) for r in rows]


def test_take_edges_never_cut_through_a_sentence():
    import takes
    lines = [(7.0, 8.2), (19.5, 21.0)]
    a, b = takes._edges(8.0, 20.0, lines, None, 60)
    assert not any(s + 0.15 < e < t - 0.15 for e in (a, b) for s, t in lines), (a, b)
    assert 6.7 <= a <= 8.5 and 19.0 <= b <= 21.5, (a, b)  # the nearest sentence edge, not far away
    assert takes._edges(4.0, 9.0, [], None, 60) == (4.0, 9.0)  # B-roll: picture cuts stay where they are
    sound = np.full(120, -20.0)  # half seconds; pauses at 10.5-11 s and 28.5-29 s inside one minute-long line
    sound[21], sound[57] = -55, -60
    a, b = takes._edges(10.0, 30.0, [(0.0, 60.0)], sound, 60)
    assert 10.5 <= a <= 11.0 and 28.5 <= b <= 29.0, (a, b)


def test_good_takes_are_cut_into_their_own_clips_once():
    import subprocess
    import takes
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        src = data / "talk.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:d=6:r=30", "-f", "lavfi",
                        "-i", "sine=d=6", "-pix_fmt", "yuv420p", "-shortest", str(src)], check=True)
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, ?, 'video', 1, 6)", (str(src),))
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 0.5, 1.3, 'Hi there')")
        for tid, a, b, use in ((1, 0.0, 1.0, 0), (2, 1.0, 3.0, 1), (3, 3.0, 5.5, None)):
            db.execute("INSERT INTO takes(id, file_id, start, stop, kind, usable, source) VALUES (?, 1, ?, ?, 'B', ?, 'auto')",
                       (tid, a, b, use))
        db.execute("INSERT INTO takes(id, file_id, start, stop, kind, eyes, source) VALUES (5, 1, 5.5, 6, 'A', 0.2, 'auto')")
        db.commit()
        assert takes.cut_good(db, data) == 2
        assert takes.clip_path(db, data, 1) is None  # marked not usable: never cut
        assert takes.clip_path(db, data, 5) is None  # eyes off the lens: Not usable, never cut
        start, stop = db.execute("SELECT start, stop FROM takes WHERE id=2").fetchone()
        assert start <= 0.5  # moved out of "Hi there" instead of starting mid-word
        for tid in (2, 3):
            a, b = db.execute("SELECT start, stop FROM takes WHERE id=?", (tid,)).fetchone()
            got = media.probe(takes.clip_path(db, data, tid))
            assert abs(got["duration"] - (b - a)) < 0.1 and got["audio_codec"] and got["width"] == 320, (tid, got)
        made = takes.clip_path(db, data, 2).stat().st_mtime_ns
        real_sound = takes._sound
        takes._sound = lambda path: (_ for _ in ()).throw(AssertionError("read the sound again for takes already cut"))
        try:
            assert takes.cut_good(db, data) == 0 and takes.clip_path(db, data, 2).stat().st_mtime_ns == made
        finally:
            takes._sound = real_sound
        (data / "broken.mp4").write_bytes(b"not a video")  # one take that can't be cut doesn't stop the rest
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (2, ?, 'video', 1, 6)", (str(data / "broken.mp4"),))
        db.execute("INSERT INTO takes(id, file_id, start, stop, kind, usable, source) VALUES (4, 2, 0, 3, 'B', 1, 'auto')")
        db.commit()
        assert takes.cut_good(db, data) == 0 and takes.clip_path(db, data, 4) is None
        db.execute("UPDATE takes SET stop=2.6 WHERE id=2")
        db.commit()
        assert takes.cut_good(db, data) == 1
        assert len(list((data / "takes").glob("2-*.mp4"))) == 1 and not list((data / "takes").glob("*.part*"))

def test_takes_split_footage_into_pickable_a_and_b_roll():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        (data / "files/1").mkdir(parents=True)
        room, hands, other = unit([1, 0, 0]), unit([0, 1, 0]), unit([0, 0, 1])
        rng = np.random.default_rng(0)
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, '/raw/IMG_1.MOV', 'video', 1, 60)")
        # 0-30 s: someone talks to camera (a wobble at 15 s); 30-60 s: hands, silent, steady; 50-60 s too dark
        for i, t in enumerate(range(1, 60, 2)):
            px = rng.integers(0, 20 if t > 50 else 255, (160, 90, 3), dtype=np.uint8)
            Image.fromarray(px).save(data / f"files/1/f{i}.jpg")
            emb = hands if t >= 30 or t == 15 else room
            db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (1, ?, ?, ?)",
                       (t, f"files/1/f{i}.jpg", store.to_blob(emb)))
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 0.5, 10, 'I came here in 2014')")
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 10.5, 29, 'and I was a nurse before')")
        db.execute("INSERT INTO faces(file_id, t) VALUES (1, 5)")
        real = ai.embed_text
        ai.embed_text = lambda prompt: other  # labels: no label wins, and no model is loaded
        tagger._labels.cache_clear()
        try:
            import takes
            takes.build_missing(db, data)
            rows = db.execute("SELECT * FROM takes ORDER BY start").fetchall()
            assert [(r["start"], r["stop"]) for r in rows] == [(0, 30), (30, 40), (40, 50), (50, 60)], \
                [(r["start"], r["stop"]) for r in rows]  # no cut mid-sentence; the steady stretch in pieces
            assert [r["kind"] for r in rows] == ["A", "B", "B", "B"] and "nurse" in rows[0]["said"]
            assert [r["usable"] for r in rows] == [None, None, None, 0] and rows[3]["notes"] == "too dark"

            fake_clip = lambda text: 0.3 * hands
            assert takes.search(db, "nurse", embed=fake_clip)[0]["kind"] == "A"  # words said beat looks
            assert len(takes.search(db, kind="B")) == 3 and len(takes.search(db, use="no")) == 1

            log = {"clips": [{"file": "/elsewhere/IMG_1.MOV",  # matched by name: only one file has it
                              "segments": [{"in": 2, "out": 8, "kind": "A", "subject": "her start", "best": True}],
                              "exclude": [{"in": 50, "out": 60, "why": "lens covered"}]}]}
            assert takes.load_log(db, data, log) == (1, [])
            takes.build(db, data, 1)  # reviewed takes are kept
            rows = db.execute("SELECT * FROM takes ORDER BY start").fetchall()
            # the rest of the file keeps its automatic cuts; an excluded range is still cut into pieces
            assert [(r["start"], r["stop"]) for r in rows] == [(0, 2), (2, 8), (8, 30), (30, 40), (40, 50), (50, 60)]
            assert [(r["usable"], r["best"], r["about"] or r["notes"], r["source"]) for r in rows] == \
                [(None, 0, None, "auto"), (1, 1, "her start", "review"), (None, 0, None, "auto"),
                 (None, 0, None, "auto"), (None, 0, None, "auto"), (0, 0, "lens covered", "review")]
        finally:
            ai.embed_text = real
            tagger._labels.cache_clear()


def test_old_sound_only_vetoes_are_lifted():
    import sqlite3
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        db.execute("INSERT INTO files(id, path, kind, mtime) VALUES (1, '/raw/a.MOV', 'video', 1)")
        for tid, notes in ((1, "sound too faint for clear words (the camera's own mic); the picture works under a voice-over"),
                           (2, "sound cuts out (mic dropouts)"), (3, "setup and a cut-off retake"),
                           (4, "transcript unclear; listen before ruling it out; the picture works under a voice-over")):
            db.execute("INSERT INTO takes(id, file_id, start, stop, kind, usable, notes, source) VALUES (?, 1, 0, 5, 'A', 0, ?, 'review')",
                       (tid, notes))
        db.commit()
        for col in ("heard", "mark", "why", "eyes", "focus", "clear"):  # a library made before these columns
            db.execute(f"ALTER TABLE takes DROP COLUMN {col}")
        db.execute("UPDATE takes SET usable=0")
        db.commit()
        db.close()
        db = store.connect(data)
        rows = [tuple(r) for r in db.execute("SELECT id, usable, heard FROM takes ORDER BY id")]
        assert rows == [(1, None, 0), (2, None, 0), (3, 0, None), (4, None, None)], rows  # a reviewer unsure: measured
        assert "conf" in {r[1] for r in db.execute("PRAGMA table_info(segments)")}
        assert db.execute("SELECT name FROM sqlite_master WHERE name='looks'").fetchone()


def test_a_hanging_cut_is_stopped_and_skipped():
    import subprocess
    import takes
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        src = data / "talk.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:d=4:r=30",
                        "-pix_fmt", "yuv420p", str(src)], check=True)
        try:
            media.cut_take(src, 0, 3, data / "out.mp4", timeout=0.01)
            raise AssertionError("no time limit")
        except subprocess.TimeoutExpired:
            pass
        assert not list(data.glob("out*"))  # nothing half-written left behind
        db = store.connect(data)
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, ?, 'video', 1, 4)", (str(src),))
        db.execute("INSERT INTO takes(id, file_id, start, stop, kind, source) VALUES (1, 1, 0, 3, 'B', 'auto')")
        db.commit()
        real = media.cut_take
        media.cut_take = lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("ffmpeg", 1))
        try:
            said = []
            assert takes.cut_good(db, data, say=said.append) == 0 and "couldn't cut take 1" in said[0]
        finally:
            media.cut_take = real


def test_sound_that_stalls_ffmpegs_own_aac_encoder_still_cuts():
    # ffmpeg's built-in AAC encoder spins forever on some iPhone speech; no made-up sound
    # reproduces it, so this runs only where GLIMPSE_STALL_CLIP names a clip that does (285.75 s in).
    src = Path(os.environ.get("GLIMPSE_STALL_CLIP", ""))
    if not src.is_file():
        return
    with tempfile.TemporaryDirectory() as tmp:
        out = media.cut_take(src, 285.75, 287.25, Path(tmp) / "out.mp4", timeout=30)
        assert '"codec_type": "audio"' in media._run(["ffprobe", "-v", "error", "-show_entries",
                                                       "stream=codec_type", "-of", "json", str(out)])


def test_eye_contact_rule():
    import checks
    face = lambda cx, yaw, pitch=3, gaze=(0, 0): {"box": [cx - 0.07, 0.3, 0.14, 0.08], "yaw": yaw, "pitch": pitch,
                                                  "gaze": list(gaze) if gaze else None}
    # readings from Acme Spa, 2026-12-21: Speaker A at the left edge faces the lens with her head turned ~20 degrees
    assert checks.on_camera(face(0.22, 20, gaze=(-0.08, -0.09)))
    assert checks.on_camera(face(0.43, -4.3, gaze=(0.0, 0.05)))  # Speaker B in the middle
    assert checks.on_camera(face(0.5, 0, gaze=None))  # no pupils found: the head decides
    assert not checks.on_camera(face(0.22, 52.6, gaze=(0.02, -0.04)))  # Speaker A turned to the others
    assert not checks.on_camera(face(0.72, 6.6, pitch=11, gaze=(0.0, 0.17)))  # Speaker C reading the card: pupils low
    assert not checks.on_camera(face(0.89, 2.8, pitch=21, gaze=(-0.01, 0.44)))  # Speaker C looking down at her mic
    assert not checks.on_camera(face(0.5, 0, gaze=(0.3, 0.0)))  # eyes to the side, head still


def test_soft_faces():
    import checks
    f = lambda x, sharp, w=0.14: {"box": [x, 0.3, w, 0.08], "sharp": sharp}
    # Acme Spa sofa, 2026-12-21: all three sharp, but glasses give the middle face three times the edges
    seconds = [[f(0.13, 1500), f(0.43, 3250), f(0.74, 1100)] for _ in range(20)]
    seconds.append([f(0.13, 1480), f(0.43, 3300), f(0.74, 300)])  # the face on the right goes soft
    usual = checks.usual_sharpness(seconds)
    assert [checks.soft(x, u) for x, u in zip(seconds[0], usual[0])] == [False, False, False]
    assert [checks.soft(x, u) for x, u in zip(seconds[-1], usual[-1])] == [False, False, True]
    tiny = [[f(0.5, 10, w=0.03)]]  # a far-away face in the background doesn't count
    assert not checks.soft(tiny[0][0], checks.usual_sharpness(tiny)[0][0])


def test_looks_are_read_once_per_second():
    import subprocess
    import checks
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        src = data / "room.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:d=3.5:r=30",
                        "-pix_fmt", "yuv420p", str(src)], check=True)
        db = store.connect(data)
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, ?, 'video', 1, 3.5)", (str(src),))
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (2, '/gone.MOV', 'video', 1, 9)")
        assert checks.look_missing(db, data) == 1  # a missing original is skipped, not an error
        rows = [tuple(r) for r in db.execute("SELECT file_id, t, faces FROM looks ORDER BY t")]
        assert rows == [(1, 0.0, "[]"), (1, 1.0, "[]"), (1, 2.0, "[]"), (1, 3.0, "[]")], rows
        assert checks.look_missing(db, data) == 0  # done once


def _talk_wav(path, parts):
    """Speech-like sound: a tone that comes and goes (0.3 s on, 0.2 s off) over steady room noise, per (seconds, voice, room)."""
    import wave
    rng = np.random.default_rng(0)
    chunks = []
    for secs, voice, room in parts:
        t = np.arange(int(16000 * secs)) / 16000
        chunks.append(np.sin(2 * np.pi * 220 * t) * voice * ((t % 0.5) < 0.3) + rng.normal(scale=room, size=len(t)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(np.concatenate(chunks), -1, 1) * 32767).astype("<i2").tobytes())


def test_take_scores_from_looks_and_speech():
    import checks
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        _talk_wav(data / "talk.wav", [(10, 0.1, 0.0005), (10, 0.02, 0.01)])  # clear, then a voice barely over the room
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, ?, 'video', 1, 20)", (str(data / "talk.wav"),))
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (2, '/gone.MOV', 'video', 1, 9)")
        face = lambda x, yaw=0, sharp=400: {"box": [x, 0.3, 0.14, 0.08], "yaw": yaw, "pitch": 2, "gaze": [0, 0], "sharp": sharp}
        for t in range(20):
            faces = [] if t >= 10 else [face(0.25, yaw=60 if t >= 7 else 12), face(0.6, sharp=100 if t in (3, 4) else 400)]
            db.execute("INSERT INTO looks(file_id, t, faces) VALUES (1, ?, ?)", (t, json.dumps(faces)))
        db.execute("INSERT INTO segments(file_id, start, stop, text, conf) VALUES (1, 0.2, 9.8, 'hello', 0.95)")
        db.execute("INSERT INTO segments(file_id, start, stop, text, conf) VALUES (1, 10.2, 19.8, 'hello', 0.9)")
        for tid, fid, a, b, kind in ((1, 1, 0, 10, "A"), (2, 1, 10, 20, "A"), (3, 2, 0, 9, "B")):
            db.execute("INSERT INTO takes(id, file_id, start, stop, kind, source) VALUES (?, ?, ?, ?, ?, 'auto')", (tid, fid, a, b, kind))
        assert checks.score_takes(db, data) == 3
        got = {r["id"]: (r["eyes"], r["focus"], r["clear"]) for r in db.execute("SELECT * FROM takes")}
        assert got[1][:2] == (0.7, 0.8) and 0.9 <= got[1][2] <= 0.95, got  # 3 s looking away, 2 s with a face soft
        assert got[2][:2] == (None, None) and got[2][2] < 0.2, got  # no faces seen; words buried in room noise
        assert got[3] == (None, None, None), got  # not looked at yet, no sound: nothing held against it


def test_group_takes_are_split_where_everyone_looks():
    import takes
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, '/gone.MOV', 'video', 1, 40)")
        face = lambda x, yaw=0: {"box": [x, 0.3, 0.14, 0.08], "yaw": yaw, "pitch": 2, "gaze": [0, 0], "sharp": 400}
        for t in range(40):  # all three look at 5-10 s; at 20-24 s one of them isn't found; at 30-31 s too short
            faces = [face(0.2), face(0.45), face(0.7, yaw=0 if 5 <= t <= 10 or 20 <= t <= 24 or t in (30, 31) else 80)]
            db.execute("INSERT INTO looks(file_id, t, faces) VALUES (1, ?, ?)",
                       (t, json.dumps(faces[:2] if 20 <= t <= 24 else faces)))
        for tid, usable in ((1, 1), (2, 0)):  # the second one was ruled out: left alone
            db.execute("INSERT INTO takes(id, file_id, start, stop, kind, source, eyes, usable) "
                       "VALUES (?, 1, 0, 40, 'A', 'review', 0.2, ?)", (tid, usable))
        assert takes.split_groups(db) == 1
        got = [tuple(r) for r in db.execute("SELECT start, stop, kind, source, usable FROM takes WHERE id > 2")]
        assert got == [(5.0, 10.0, "A", "review", None)], got
        assert takes.split_groups(db) == 0  # once is enough
        assert db.execute("SELECT COUNT(*) FROM takes").fetchone()[0] == 3  # the long take is still there
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (2, '/solo.MOV', 'video', 1, 20)")
        for t in range(20):
            db.execute("INSERT INTO looks(file_id, t, faces) VALUES (2, ?, ?)", (t, json.dumps([face(0.45, yaw=0 if t < 8 else 80)])))
        db.execute("INSERT INTO takes(id, file_id, start, stop, kind, source, eyes) VALUES (9, 2, 0, 20, 'A', 'auto', 0.4)")
        assert takes.split_groups(db) == 0  # one person: only when that take is named
        db.execute("UPDATE takes SET heard=0 WHERE id=9")
        assert takes.split_groups(db, [9]) == 1 and takes.split_groups(db, [9]) == 0
        assert db.execute("SELECT heard, notes LIKE '%; sound not clear' FROM takes WHERE id > 9").fetchone()[:] == (0, 1)
        assert tuple(db.execute("SELECT start, stop FROM takes WHERE id > 9").fetchone()) == (0.0, 7.0)


def test_speech_lost_to_a_dead_mic_is_not_clear():
    import checks
    levels = np.array([-180.0] * 30 + [-25.0] * 10)  # 4 s with 1 s of sound in it
    assert checks._clear(0, 4, [(0, 4, 0.95)], levels) == 0.0
    assert checks._clear(0, 1.5, [(0, 1.5, 0.95)], levels) is None  # too short to tell


def test_speech_conf_is_filled_in_once():
    import checks
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        db.execute("INSERT INTO files(id, path, kind, mtime) VALUES (1, '/raw/a.MOV', 'video', 1)")
        (data / "files/1").mkdir(parents=True)
        (data / "files/1/voice.flac").write_bytes(b"x")
        for a, b in ((1.0, 4.0), (5.0, 7.0), (9.0, 10.0)):
            db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, ?, ?, 'w')", (a, b))
        calls, real = [], ai.transcribe
        ai.transcribe = lambda path: calls.append(path) or ([(1.0, 4.0, "w", 0.9), (5.02, 7.0, "w", 0.6)], "en")
        try:
            assert checks.speech_missing(db, data) == 1
            assert checks.speech_missing(db, data) == 0  # tried once is enough
        finally:
            ai.transcribe = real
        assert [r[0] for r in db.execute("SELECT conf FROM segments ORDER BY start")] == [0.9, 0.6, None]
        assert len(calls) == 1


def test_verdicts_follow_picture_and_sound():
    import checks
    bars = {"eyes": 0.7, "focus": 0.7, "clear": 0.7}
    take = lambda **k: {"kind": "A", "usable": None, "notes": None, "heard": None, "eyes": 0.9, "focus": 1.0,
                        "clear": 0.9, "mark": None, "why": None} | k
    v = lambda **k: checks.verdict(take(**k), bars)
    assert v() == ("ready", "")
    assert v(eyes=0.4) == ("no", "eyes off the lens (on it 40% of the take)")
    assert v(focus=0.5) == ("no", "a face out of focus (sharp 50% of the take)")
    assert v(clear=0.3) == ("voiceover", "words not clear (30%)")
    assert v(heard=0, notes="sound too faint") == ("voiceover", "sound too faint")
    assert v(usable=0, notes="too dark") == ("no", "too dark")
    assert v(usable=1, eyes=0.4)[0] == "no"  # a reviewer's pick still has to pass
    assert v(kind="B", eyes=0.1, clear=0.1) == ("ready", "")  # B-roll: only the picture counts, and eyes don't
    assert v(eyes=None, focus=None, clear=None) == ("ready", "not checked yet")
    assert v(usable=0, notes="too dark", mark=1) == ("ready", "you marked it good")
    assert v(mark=0, why="eyes") == ("no", "you marked it: eyes off the lens")


def test_marks_move_the_bars_and_win():
    import checks
    with tempfile.TemporaryDirectory() as tmp:
        db = store.connect(Path(tmp))
        db.execute("INSERT INTO files(id, path, kind, mtime) VALUES (1, '/raw/a.MOV', 'video', 1)")
        for tid, eyes in ((1, 0.6), (2, 0.5), (3, 0.9)):
            db.execute("INSERT INTO takes(id, file_id, start, stop, kind, source, eyes, focus, clear) "
                       "VALUES (?, 1, 0, 5, 'A', 'auto', ?, 1, 0.9)", (tid, eyes))
        assert checks.bars(db) == checks.BARS
        checks.mark(db, 1, 1)  # good, though only 60% on the lens: the bar comes down to let it in
        assert checks.bars(db)["eyes"] <= 0.6
        checks.mark(db, 2, 0, "eyes")  # bad for its eyes at 50%: the bar sits between the two
        assert 0.5 < checks.bars(db)["eyes"] <= 0.6 and checks.bars(db)["clear"] == checks.BARS["clear"]
        assert tuple(db.execute("SELECT mark, why FROM takes WHERE id=2").fetchone()) == (0, "eyes")
        checks.mark(db, 2, None)  # changed their mind
        assert tuple(db.execute("SELECT mark, why FROM takes WHERE id=2").fetchone()) == (None, None)
        try:
            checks.mark(db, 3, 0, "colour")
            raise AssertionError("an unknown reason was taken")
        except ValueError:
            pass
        assert checks.fit([], [], 0.7) == 0.7 and checks.fit([], [0.8], 0.7) > 0.8


def test_best_first_and_more_like_this():
    import checks
    import takes
    with tempfile.TemporaryDirectory() as tmp:
        db = store.connect(Path(tmp))
        sofa, room = unit([1, 0.1, 0]), unit([0, 1, 0])
        db.execute("INSERT INTO files(id, path, kind, mtime, duration) VALUES (1, '/raw/sofa.MOV', 'video', 1, 50)")
        for t in range(1, 40, 2):
            db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (1, ?, 'x.jpg', ?)", (t, store.to_blob(sofa if t < 30 else room)))
        for row in ((1, 0, 10, "A", 0.9, 1.0, 0.95),   # on the sofa, all good
                    (2, 10, 20, "A", 0.95, 1.0, 0.3),  # on the sofa, words unclear: under a voiceover
                    (3, 20, 30, "A", 0.2, 1.0, 0.9),   # on the sofa, looking away
                    (4, 30, 40, "B", None, 0.9, None)):  # the room
            db.execute("INSERT INTO takes(id, file_id, start, stop, kind, eyes, focus, clear, source) VALUES (?,1,?,?,?,?,?,?,'auto')", row)
        db.execute("INSERT INTO takes(id, file_id, start, stop, kind, source) VALUES (5, 1, 45, 50, 'B', 'auto')")  # not checked
        hits = takes.search(db, sort="best")
        assert [(h["id"], h["verdict"]) for h in hits] == [(1, "ready"), (4, "ready"), (5, "ready"), (2, "voiceover"), (3, "no")], \
            [(h["id"], h["verdict"]) for h in hits]
        assert [h["id"] for h in takes.search(db, use="voiceover")] == [2]
        assert [h["id"] for h in takes.search(db, use="unchecked")] == [5]
        assert {h["id"] for h in takes.search(db, use="yes")} == {1, 4, 5}
        assert [h["id"] for h in takes.search(db, like=1)] == [2, 3]  # the other sofa takes, usable first; not the room
        assert takes.search(db, like=5) == [] and takes.search(db, like=99) == []  # nothing to compare with
        checks.mark(db, 3, 1)
        top = takes.search(db, sort="best")[0]
        assert top["id"] == 3 and top["reason"] == "you marked it good"

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
