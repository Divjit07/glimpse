"""Local web app: search API, file details, people, tags, media streaming. Binds to 127.0.0.1 only."""
import json
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal

import search
import store
import tagger

HERE = Path(__file__).parent
app = FastAPI(title="Glimpse")


@app.middleware("http")
async def revalidate(request, call_next):
    # Browsers otherwise keep stale copies of the page (and of previews, since ids get reused).
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.get("/api/search")
def api_search(q: str = "", person: int | None = None, tag: str | None = None):
    with closing(store.connect()) as db:
        return search.search(db, q, person, tag)


@app.get("/api/file/{fid}")
def api_file(fid: int):
    with closing(store.connect()) as db:
        f = db.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
        if not f:
            raise HTTPException(404, "Not in the library")
        q = lambda sql: [dict(r) for r in db.execute(sql, (fid,))]
        frames = q("SELECT t, image FROM frames WHERE file_id=? ORDER BY t")
        width, height = search._size(frames[0]["image"]) if frames else (None, None)
        meta = json.loads(f["meta"] or "{}")
        return {
            "id": fid, "name": Path(f["path"]).name, "path": f["path"], "kind": f["kind"],
            "size": f["size"], "meta": meta,
            "width": width, "height": height,  # upright, as it plays
            "specs": search.specs(meta, (width, height)),
            "frames": frames,
            "descriptions": q("SELECT t,caption,model FROM vision WHERE file_id=? ORDER BY t"),
            "transcript": q("SELECT start, stop, text, en FROM segments WHERE file_id=? ORDER BY start"),
            "people": q("SELECT p.id, p.name, MIN(fc.crop) AS crop, MIN(fc.t) AS t FROM faces fc "
                        "JOIN people p ON p.id = fc.person_id WHERE fc.file_id=? GROUP BY p.id"),
            "tags": tagger.visible(db, fid),
        }


@app.get("/api/library")
def api_library():
    """Totals for the library's own label."""
    with closing(store.connect()) as db:
        r = db.execute("SELECT COUNT(*) AS files, COALESCE(SUM(kind='video'), 0) AS videos, "
                       "COALESCE(SUM(kind='image'), 0) AS photos, COALESCE(SUM(kind='audio'), 0) AS audio, "
                       "COALESCE(SUM(CASE WHEN kind != 'image' THEN duration END), 0) AS seconds FROM files").fetchone()
        people = db.execute("SELECT COUNT(DISTINCT person_id) FROM faces WHERE person_id IS NOT NULL").fetchone()[0]
    return {**dict(r), "people": people}


@app.get("/api/tags")
def api_tags():
    """Every label with its file count; AI labels also list the descriptions they look for."""
    with closing(store.connect()) as db:
        rows = {r["tag"].lower(): dict(r, prompts=[]) for r in db.execute(
            "SELECT tag, MIN(kind) AS kind, COUNT(*) AS files FROM tags WHERE source != 'hidden' GROUP BY tag")}
        for r in tagger.vocab(db):
            row = rows.setdefault(r["name"].lower(), {"tag": r["name"], "kind": r["kind"], "files": 0, "prompts": []})
            row["prompts"].append(r["prompt"])
        db.commit()
    return sorted(rows.values(), key=lambda r: (tagger.KINDS.index(r["kind"]), -r["files"], r["tag"].lower()))


def _label(text):
    text = " ".join((text or "").split())
    if not text:
        raise HTTPException(422, "Empty label")
    return text


def _known(db, tag):
    if not (db.execute("SELECT 1 FROM tags WHERE tag=?", (tag,)).fetchone() or tagger.is_ai(db, tag)):
        raise HTTPException(404, "No such label")


class Teach(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    prompt: str = Field(min_length=3, max_length=200)
    kind: Literal["about", "shot", "scene", "action"] = "about"


@app.post("/api/tags")
def api_teach(body: Teach):
    """New AI label: Glimpse tags every file that looks like the description, now and on later index runs."""
    with closing(store.connect()) as db:
        tagger.teach(db, store.DATA, _label(body.name), _label(body.prompt), body.kind)
    return api_tags()


class EditLabel(BaseModel):
    name: str | None = Field(None, max_length=40)
    prompt: str | None = Field(None, max_length=200)


@app.patch("/api/tags/{tag:path}")
def api_edit_label(tag: str, body: EditLabel):
    """Rename a label everywhere (naming it like another label merges the two) and/or change what an AI label
    looks for."""
    with closing(store.connect()) as db:
        _known(db, tag)
        if body.name is not None:
            tag_was, tag = tag, _label(body.name)
            tagger.rename(db, tag_was, tag)
            db.commit()
        if body.prompt is not None:
            tagger.teach(db, store.DATA, tag, _label(body.prompt))
    return api_tags()


@app.delete("/api/tags/{tag:path}")
def api_drop_label(tag: str):
    """Delete a label from every file; index runs don't bring it back."""
    with closing(store.connect()) as db:
        _known(db, tag)
        tagger.drop(db, tag)
        db.commit()
    return api_tags()


class NewTag(BaseModel):
    tag: str = Field(min_length=1, max_length=40)


@app.post("/api/file/{fid}/tags")
def api_add_tag(fid: int, body: NewTag):
    tag = " ".join(body.tag.split())
    if not tag:
        raise HTTPException(422, "Empty tag")
    with closing(store.connect()) as db:
        if not db.execute("SELECT 1 FROM files WHERE id=?", (fid,)).fetchone():
            raise HTTPException(404, "Not in the library")
        tagger.add(db, fid, tag)
        db.commit()
        return tagger.visible(db, fid)


@app.delete("/api/file/{fid}/tags/{tag:path}")  # :path so a tag with "/" still works
def api_remove_tag(fid: int, tag: str):
    with closing(store.connect()) as db:
        tagger.remove(db, fid, tag)
        db.commit()
        return tagger.visible(db, fid)


@app.get("/api/people")
def api_people():
    with closing(store.connect()) as db:
        return [dict(r) for r in db.execute(
            "SELECT p.id, p.name, COUNT(DISTINCT f.file_id) AS files, MIN(f.crop) AS crop "
            "FROM people p JOIN faces f ON f.person_id = p.id GROUP BY p.id "
            "ORDER BY files DESC, p.id")]


class Rename(BaseModel):
    name: str = Field(max_length=80)


@app.post("/api/people/{pid}")
def api_rename(pid: int, body: Rename):
    """Name a face group. Giving it a name another group already has merges the two."""
    name = body.name.strip() or None
    with closing(store.connect()) as db:
        if not db.execute("SELECT 1 FROM people WHERE id=?", (pid,)).fetchone():
            raise HTTPException(404, "No such person")
        twin = name and db.execute("SELECT id FROM people WHERE name = ? COLLATE NOCASE AND id != ?",
                                   (name, pid)).fetchone()
        if twin:
            db.execute("UPDATE faces SET person_id=? WHERE person_id=?", (twin["id"], pid))
            db.execute("DELETE FROM people WHERE id=?", (pid,))
            pid = twin["id"]
        else:
            db.execute("UPDATE people SET name=? WHERE id=?", (name, pid))
        db.commit()
        return {"id": pid, "name": name}


@app.get("/media/{fid}")
def media_file(fid: int):
    """Stream the original, or the browser-friendly proxy when one was made. Range requests work."""
    with closing(store.connect()) as db:
        f = db.execute("SELECT path FROM files WHERE id=?", (fid,)).fetchone()
    if not f:
        raise HTTPException(404, "Not in the library")
    proxy = store.DATA / "files" / str(fid) / "proxy.mp4"
    path = proxy if proxy.exists() else Path(f["path"])
    if not path.exists():
        raise HTTPException(410, "The file has moved or been deleted; re-run the index")
    return FileResponse(path)


(store.DATA / "files").mkdir(parents=True, exist_ok=True)
app.mount("/data/files", StaticFiles(directory=store.DATA / "files"), name="previews")
app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="app")
