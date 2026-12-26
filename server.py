"""Local web app: clients, uploads, search API, file details, people, tags, media streaming. Binds to 127.0.0.1 only.

Every library call carries ?p=<client>, so each client's footage, labels and people stay apart."""
import json
import queue
import threading
from collections import deque
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import checks
import indexer
import projects
import search
import store
import tagger
import takes

HERE = Path(__file__).parent
app = FastAPI(title="Glimpse")


@app.middleware("http")
async def this_mac_only(request, call_next):
    """Other websites open in the same browser must not be able to read or change the library."""
    writing = request.method not in ("GET", "HEAD")
    if not projects.is_local(request.headers.get("host"), request.headers.get("origin") if writing else None):
        return JSONResponse({"detail": "Glimpse only answers pages from this Mac"}, status_code=403)
    response = await call_next(request)
    # Browsers otherwise keep stale copies of the page (and of previews, since ids get reused).
    response.headers.setdefault("Cache-Control", "no-cache")
    return response


def client(p: str = "") -> dict:
    """The client a request is about: ?p=<slug>, or the only client there is."""
    found = projects.get(p) if p else None
    if not found and not p:
        everyone = projects.everyone()
        found = everyone[0] if len(everyone) == 1 else None
    if not found:
        raise HTTPException(404, "No such client" if p else "Pick a client")
    return found


def lib(project: dict = Depends(client)) -> Path:
    return project["data"]


# ---------- clients, uploads and indexing ----------
def _public(p):
    with closing(store.connect(p["data"])) as db:
        files = db.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    profile = p["profile"].read_text(errors="replace") if p["profile"].is_file() else None
    return {"slug": p["slug"], "name": p["name"], "niche": p["niche"], "files": files,
            "raw": str(p["raw"]), "brand": str(p["brand"]), "brand_files": projects.brand_files(p),
            "profile": profile, "profile_path": str(p["profile"]), "job": _job_view(p["slug"])}


@app.get("/api/projects")
def api_projects():
    return [_public(p) for p in projects.everyone()]


class NewClient(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    niche: str = Field("", max_length=40)


@app.post("/api/projects")
def api_new_client(body: NewClient):
    try:
        return _public(projects.create(body.name, body.niche))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.put("/api/projects/{slug}/upload/{kind}/{rel:path}")
async def api_upload(slug: str, kind: Literal["raw", "brand"], rel: str, request: Request):
    """One file per request, its bytes as the body, so 4K footage streams to disk without being held in memory."""
    p = client(slug)
    size = request.headers.get("content-length")
    size = int(size) if size and size.isdigit() else None
    try:
        path, already = projects.destination(p, kind, rel, size)
        if not already:
            await projects.save(path, request.stream(), size)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"path": str(path), "already": already}


JOBS = {}  # slug -> {"state": queued | indexing | done | failed, "log": last lines}
WORK = queue.Queue()


def _job_view(slug):
    job = JOBS.get(slug)
    return job and {"state": job["state"], "log": list(job["log"])}


def _worker():
    """Index one client at a time in the background; search keeps working while it runs."""
    while True:
        slug = WORK.get()
        job, p = JOBS[slug], projects.get(slug)
        job["state"] = "indexing"
        try:
            if p["raw"].is_dir():
                indexer.scan(p["raw"], p["data"], log=job["log"].append)
            job["state"] = "done"
        except BaseException as e:  # scan stops with SystemExit on a bad folder; the server must live on
            job["log"].append(f"Indexing stopped: {e}")
            job["state"] = "failed"


threading.Thread(target=_worker, daemon=True, name="indexer").start()


@app.post("/api/projects/{slug}/index")
def api_index(slug: str):
    """Index the client's raw folder: new and changed files are added, removed ones dropped."""
    client(slug)
    if (JOBS.get(slug) or {}).get("state") != "queued":
        JOBS[slug] = {"state": "queued", "log": deque(maxlen=40)}
        WORK.put(slug)
    return _job_view(slug)


@app.get("/api/projects/{slug}/status")
def api_status(slug: str):
    client(slug)
    return _job_view(slug) or {"state": "idle", "log": []}


@app.get("/brand/{slug}/{name:path}")
def brand_file(slug: str, name: str):
    root = client(slug)["brand"].resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "Not in the brand kit")
    return FileResponse(path)


# ---------- the client's library ----------
@app.get("/api/search")
def api_search(q: str = "", person: int | None = None, tag: str | None = None,
               limit: int = Query(60, ge=1, le=500), data: Path = Depends(lib)):
    with closing(store.connect(data)) as db:
        return search.search(db, q, person, tag, limit)


@app.get("/api/takes")
def api_takes(q: str = "", kind: str | None = Query(None, pattern="^[AB]$"),
              use: str | None = Query(None, pattern="^(yes|voiceover|no|unchecked)$"), person: int | None = None,
              tag: str | None = None, limit: int = Query(300, ge=1, le=5000),
              sort: str | None = Query(None, pattern="^best$"), like: int | None = None, data: Path = Depends(lib)):
    with closing(store.connect(data)) as db:
        return takes.search(db, q, kind, use, person, tag, limit, sort=sort, like=like)


@app.get("/api/takes/{tid}")
def api_take(tid: int, data: Path = Depends(lib)):
    """One take with its checks and verdict, and the bars it was judged by."""
    with closing(store.connect(data)) as db:
        t = db.execute("SELECT * FROM takes WHERE id=?", (tid,)).fetchone()
        if not t:
            raise HTTPException(404, "No such take")
        bars = checks.bars(db)
        verdict, reason = checks.verdict(t, bars)
        return {**dict(t), "labels": json.loads(t["labels"] or "[]"), "verdict": verdict, "reason": reason, "bars": bars}


class Mark(BaseModel):
    mark: Literal[0, 1] | None
    why: Literal["eyes", "focus", "sound", "other"] | None = None


@app.post("/api/takes/{tid}/mark")
def api_mark(tid: int, body: Mark, data: Path = Depends(lib)):
    """Your own call on a take: good (1), bad (0) and why, or cleared (null). It wins over the checks, and moves
    each check's bar to fit all your marks."""
    with closing(store.connect(data)) as db:
        try:
            checks.mark(db, tid, body.mark, body.why)
        except KeyError:
            raise HTTPException(404, "No such take")
    return api_take(tid, data)


@app.get("/api/bars")
def api_bars(data: Path = Depends(lib)):
    with closing(store.connect(data)) as db:
        return {"bars": checks.bars(db), "start": checks.BARS,
                "marks": db.execute("SELECT COUNT(*) FROM takes WHERE mark IS NOT NULL").fetchone()[0]}


@app.get("/api/file/{fid}")
def api_file(fid: int, data: Path = Depends(lib)):
    with closing(store.connect(data)) as db:
        f = db.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
        if not f:
            raise HTTPException(404, "Not in the library")
        q = lambda sql: [dict(r) for r in db.execute(sql, (fid,))]
        frames = q("SELECT t, image FROM frames WHERE file_id=? ORDER BY t")
        width, height = search._size(frames[0]["image"], data) if frames else (None, None)
        meta = json.loads(f["meta"] or "{}")
        return {
            "id": fid, "name": Path(f["path"]).name, "path": f["path"], "kind": f["kind"],
            "size": f["size"], "meta": meta,
            "width": width, "height": height,  # upright, as it plays
            "specs": search.specs(meta, (width, height)),
            "offer": tagger.offer_line(db, fid),
            "frames": frames,
            "transcript": q("SELECT start, stop, text, en FROM segments WHERE file_id=? ORDER BY start"),
            "people": q("SELECT p.id, p.name, MIN(fc.crop) AS crop, MIN(fc.t) AS t FROM faces fc "
                        "JOIN people p ON p.id = fc.person_id WHERE fc.file_id=? GROUP BY p.id"),
            "tags": tagger.visible(db, fid),
        }


@app.get("/api/library")
def api_library(data: Path = Depends(lib)):
    """Totals for the library's own label."""
    with closing(store.connect(data)) as db:
        r = db.execute("SELECT COUNT(*) AS files, COALESCE(SUM(kind='video'), 0) AS videos, "
                       "COALESCE(SUM(kind='image'), 0) AS photos, COALESCE(SUM(kind='audio'), 0) AS audio, "
                       "COALESCE(SUM(CASE WHEN kind != 'image' THEN duration END), 0) AS seconds FROM files").fetchone()
        people = db.execute("SELECT COUNT(DISTINCT person_id) FROM faces WHERE person_id IS NOT NULL").fetchone()[0]
    return {**dict(r), "people": people}


@app.get("/api/tags")
def api_tags(data: Path = Depends(lib)):
    """Every label with its file count; AI labels also list the descriptions they look for."""
    with closing(store.connect(data)) as db:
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
    kind: Literal["about", "shot"] = "about"


@app.post("/api/tags")
def api_teach(body: Teach, data: Path = Depends(lib)):
    """New AI label: Glimpse tags every file that looks like the description, now and on later index runs."""
    with closing(store.connect(data)) as db:
        tagger.teach(db, data, _label(body.name), _label(body.prompt), body.kind)
    return api_tags(data)


class EditLabel(BaseModel):
    name: str | None = Field(None, max_length=40)
    prompt: str | None = Field(None, max_length=200)


@app.patch("/api/tags/{tag:path}")
def api_edit_label(tag: str, body: EditLabel, data: Path = Depends(lib)):
    """Rename a label everywhere (naming it like another label merges the two) and/or change what an AI label
    looks for."""
    with closing(store.connect(data)) as db:
        _known(db, tag)
        if body.name is not None:
            tag_was, tag = tag, _label(body.name)
            tagger.rename(db, tag_was, tag)
            db.commit()
        if body.prompt is not None:
            tagger.teach(db, data, tag, _label(body.prompt))
    return api_tags(data)


@app.delete("/api/tags/{tag:path}")
def api_drop_label(tag: str, data: Path = Depends(lib)):
    """Delete a label from every file; index runs don't bring it back."""
    with closing(store.connect(data)) as db:
        _known(db, tag)
        tagger.drop(db, tag)
        db.commit()
    return api_tags(data)


class NewTag(BaseModel):
    tag: str = Field(min_length=1, max_length=40)


@app.post("/api/file/{fid}/tags")
def api_add_tag(fid: int, body: NewTag, data: Path = Depends(lib)):
    tag = " ".join(body.tag.split())
    if not tag:
        raise HTTPException(422, "Empty tag")
    with closing(store.connect(data)) as db:
        if not db.execute("SELECT 1 FROM files WHERE id=?", (fid,)).fetchone():
            raise HTTPException(404, "Not in the library")
        tagger.add(db, fid, tag)
        db.commit()
        return tagger.visible(db, fid)


@app.delete("/api/file/{fid}/tags/{tag:path}")  # :path so a tag with "/" still works
def api_remove_tag(fid: int, tag: str, data: Path = Depends(lib)):
    with closing(store.connect(data)) as db:
        tagger.remove(db, fid, tag)
        db.commit()
        return tagger.visible(db, fid)


@app.get("/api/people")
def api_people(data: Path = Depends(lib)):
    with closing(store.connect(data)) as db:
        return [dict(r) for r in db.execute(
            "SELECT p.id, p.name, COUNT(DISTINCT f.file_id) AS files, MIN(f.crop) AS crop "
            "FROM people p JOIN faces f ON f.person_id = p.id GROUP BY p.id "
            "ORDER BY files DESC, p.id")]


class Rename(BaseModel):
    name: str = Field(max_length=80)


@app.post("/api/people/{pid}")
def api_rename(pid: int, body: Rename, data: Path = Depends(lib)):
    """Name a face group. Giving it a name another group already has merges the two."""
    name = body.name.strip() or None
    with closing(store.connect(data)) as db:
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


@app.get("/take/{tid}")
def take_clip(tid: int, data: Path = Depends(lib)):
    """A take's own full-quality cut (takes.cut_good); 404 until it's made, and the page then plays the file instead."""
    with closing(store.connect(data)) as db:
        path = takes.clip_path(db, data, tid)
    if not path:
        raise HTTPException(404, "This take isn't cut yet")
    return FileResponse(path, media_type="video/mp4")


@app.get("/media/{fid}")
def media_file(fid: int, data: Path = Depends(lib)):
    """Stream the original, or the browser-friendly proxy when one was made. Range requests work."""
    with closing(store.connect(data)) as db:
        f = db.execute("SELECT path FROM files WHERE id=?", (fid,)).fetchone()
    if not f:
        raise HTTPException(404, "Not in the library")
    proxy = data / "files" / str(fid) / "proxy.mp4"
    path = proxy if proxy.exists() else Path(f["path"])
    if not path.exists():
        raise HTTPException(410, "The file has moved or been deleted; re-run the index")
    return FileResponse(path)


@app.get("/data/{slug}/{rel:path}")
def preview(slug: str, rel: str):
    """Preview frames and face crops, from the client's own library folder only."""
    data = client(slug)["data"]
    root, path = (data / "files").resolve(), (data / rel).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "No such preview")
    return FileResponse(path)


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="app")
