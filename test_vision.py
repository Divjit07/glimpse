"""Offline integration test. No Ollama installation required."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import indexer, vision, store, tagger, search

def test_vision():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data = root / "library"
        Image.new("RGB", (150,90), "green").save(root/"example.jpg")
        indexer.scan(root, data, quick=True)
        model = {"name": vision.MODELS[0], "digest": "test"}
        def answer(route, payload=None):
            if route == "/api/tags":
                return {"models":[model]}
            assert payload["messages"][0]["images"]
            return {"message":{"content":json.dumps({"caption":"A garden gate.", "tags":["Green","green","gate"]})}}
        with patch.object(vision,"request",side_effect=answer) as api:
            vision.scan(root, data=data)
            db = store.connect(data)
            assert search.search(db,"garden")[0]["why"] == ["vision"]
            tagger.remove(db,1,"gate")
            tagger.add(db,1,"favorite")
            db.commit()
            vision.scan(root, data=data)
            assert api.call_count == 3
            tagger.tag_all(db,data)
            assert {r["tag"] for r in tagger.visible(db,1)} == {"favorite","green","horizontal"}
            db.close()

if __name__ == "__main__":
    test_vision()
    print("OK: vision indexing, search, reuse and manual corrections")
