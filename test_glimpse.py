"""Self-checks for the parts with real logic: face grouping, frame sampling, search ranking,
re-embedding after a search-model change, English translations, tags.

Run: uv run python test_glimpse.py   (no AI models needed; CLIP is faked)
"""
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import ai
import indexer
import media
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
        (data / "files/1").mkdir(parents=True)
        Image.new("RGB", (90, 160)).save(data / "files/1/f0.jpg")  # a vertical frame
        animals, other = unit([1, 0, 0]), unit([0, 0, 1])
        db.execute("""INSERT INTO files(id, path, kind, meta) VALUES
                      (1, '/m/a.mov', 'video', '{"created": "2024-05-01T10:00:00Z", "language": "en"}')""")
        db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (1, 1, 'files/1/f0.jpg', ?)",
                   (store.to_blob(animals),))
        db.execute("INSERT INTO segments(file_id, start, stop, text) VALUES (1, 0, 2, 'The trail ends here')")
        db.execute("INSERT INTO files(id, path, kind, meta) VALUES (2, '/m/b.jpg', 'image', '{}')")
        real = ai.embed_text
        ai.embed_text = lambda prompt: animals if "wild animal" in prompt else other
        tagger._labels.cache_clear()
        try:
            tagger.tag_all(db, data)
            names = lambda fid: [t["tag"] for t in tagger.visible(db, fid)]
            assert names(1) == ["animals", "vertical", "talking", "May 2024"], names(1)  # the month it was filmed
            assert names(2) == [], names(2)  # an image with no date or frames gets nothing made up

            tagger.remove(db, 1, "animals")
            tagger.add(db, 1, "hero shot")
            tagger.tag_all(db, data)  # a later index run keeps hand edits
            assert names(1) == ["hero shot", "vertical", "talking", "May 2024"], names(1)
            tagger.add(db, 1, "Animals")  # re-adding a removed auto tag brings it back (any case)
            assert "animals" in names(1), names(1)
        finally:
            ai.embed_text = real
            tagger._labels.cache_clear()

        zero = lambda text: np.zeros(3, np.float32)
        hit = search.search(db, "hero shot", embed=zero)[0]
        assert hit["name"] == "a.mov" and "tag" in hit["why"] and "hero shot" in [t["tag"] for t in hit["tags"]], hit
        db.close()


def test_labels_rename_merge_delete_everywhere_and_new_ai_labels():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        db = store.connect(data)
        animals, kite, other = unit([1, 0, 0]), unit([0, 1, 0]), unit([0, 0, 1])
        for fid, emb in ((1, animals), (2, kite)):
            (data / f"files/{fid}").mkdir(parents=True)
            Image.new("RGB", (90, 160)).save(data / f"files/{fid}/f0.jpg")
            db.execute("INSERT INTO files(id, path, kind, meta) VALUES (?, ?, 'video', '{}')", (fid, f"/m/{fid}.mov"))
            db.execute("INSERT INTO frames(file_id, t, image, emb) VALUES (?, 1, ?, ?)",
                       (fid, f"files/{fid}/f0.jpg", store.to_blob(emb)))
        real = ai.embed_text
        ai.embed_text = lambda p: animals if "wild animal" in p else kite if "kite" in p else other
        tagger._labels.cache_clear()
        names = lambda fid: {t["tag"] for t in tagger.visible(db, fid)}
        try:
            tagger.tag_all(db, data)
            assert {"animals", "vertical", "no talking"} <= names(1), names(1)

            tagger.rename(db, "animals", "Wildlife")  # an AI label
            tagger.rename(db, "vertical", "9:16")            # a fact label
            tagger.add(db, 1, "hero")
            tagger.add(db, 2, "Hero shot")
            tagger.rename(db, "hero", "hero shot")           # merge into an existing label
            tagger.drop(db, "no talking")
            tagger.tag_all(db, data)  # a later index run keeps all of it
            assert names(1) == {"Wildlife", "9:16", "Hero shot"}, names(1)
            assert names(2) == {"9:16", "Hero shot"}, names(2)

            tagger.teach(db, data, "blue kite", "a blue kite in a hand")  # a new AI label tags files at once
            assert "blue kite" in names(2) and "blue kite" not in names(1), (names(1), names(2))
            tagger.rename(db, "blue kite", "Blue kite")  # a change of case only
            tagger.tag_all(db, data)
            assert "Blue kite" in names(2), names(2)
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


def test_quick_scan_upgrade_preserves_choices_and_failed_scan_keeps_preview():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data = root / "catalogue"
        src = root / "blue.png"
        Image.new("RGB", (120, 80), "blue").save(src)
        original = src.read_bytes()
        def run(quick):
            indexer.scan(root, data, log=lambda _: None, quick=quick)
        with patch.object(ai, "clip", side_effect=AssertionError("no models in quick scan")):
            run(True)
            run(True)
        db = store.connect(data)
        assert db.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1
        assert search.search(db, "horizontal")[0]["name"] == src.name
        tagger.remove(db, 1, "horizontal")
        tagger.add(db, 1, "select")
        db.commit()
        with patch.object(ai, "embed_images", side_effect=RuntimeError("offline")):
            run(False)
        assert (data / "files/1/f0.jpg").is_file()
        assert db.execute("SELECT id FROM files").fetchone()[0] == 1
        tagger._labels.cache_clear()
        with patch.object(ai, "embed_images", return_value=[unit([1,0])]), \
             patch.object(ai, "find_faces", return_value=[]), \
             patch.object(ai, "embed_text", return_value=unit([0,1])):
            run(False)
        tagger._labels.cache_clear()
        fid = db.execute("SELECT file_id FROM frames WHERE emb IS NOT NULL").fetchone()[0]
        assert [r["tag"] for r in tagger.visible(db, fid)] == ["select"]
        assert src.read_bytes() == original
        db.close()


def test_low_evidence_action_abstains():
    from unittest.mock import patch
    with patch.object(tagger, "_labels", return_value=np.eye(2)):
        pairs = [("running", "a runner"), (None, "no activity")]
        assert not tagger._pick(np.array([[.128,.12]]), pairs, "action")
        assert not tagger._pick(np.array([[.25,.245]]), pairs, "action")
        assert tagger._pick(np.array([[.35,.15]]), pairs, "action") == [("running", 1.0)]


def test_library_isolation_and_categories():
    with tempfile.TemporaryDirectory() as tmp:
        a, b = (store.connect(Path(tmp) / n) for n in ("a","b"))
        assert {r["kind"] for r in tagger.vocab(a)} == {"about","shot","scene","action"}
        tagger.teach(a, Path(tmp)/"a", "Blue umbrella", "a blue umbrella", "about")
        assert tagger.is_ai(a, "Blue umbrella") and not tagger.is_ai(b, "Blue umbrella")
        a.close()
        b.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
