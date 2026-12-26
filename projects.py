"""Clients. Each client has its own library (files, labels, people, previews) in data/projects/<slug>, and its own
folder in ~/Movies/Glimpse/<Name>: raw/ for footage (one folder per upload day), brand-kit/ for the brand guide,
logos and fonts, and BRAND.md, the brand profile the director writes after reading the kit."""
import re
import time
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import media
import store

HOME = Path.home() / "Movies" / "Glimpse"  # footage and brand kits, where Finder shows them
LIBS = store.DATA / "projects"
LEGACY = "library"  # the one shared library Glimpse had before clients, if this Mac has one with files in it
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
BRAND_TYPES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".ttf", ".otf", ".woff", ".woff2",
               ".txt", ".md", ".json", ".ase"}
LOCAL = {"127.0.0.1", "localhost", "::1"}


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40].strip("-") or "client"


def create(name, niche=""):
    """A new client with an empty library. The niche picks the starting labels (see tagger.NICHES)."""
    name, niche = " ".join(name.split()), " ".join(niche.split()).lower()
    if not name:
        raise ValueError("Give the client a name")
    slug = slugify(name)
    if slug == LEGACY or get(slug):
        raise ValueError(f"There is already a client called {name}")
    folder = re.sub(r'[/:\\]+', "-", name).lstrip(".") or slug  # a folder name Finder accepts
    with closing(store.connect(LIBS / slug)) as db:
        db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                       [("name", name), ("niche", niche), ("folder", folder), ("created", str(time.time()))])
        db.commit()
    return get(slug)


def get(slug):
    """The client as a dict (slug, name, niche, data, raw, brand, profile), or None."""
    if slug == LEGACY:
        data = store.DATA
        if not _has_files(data / "glimpse.db"):
            return None
    elif SLUG.fullmatch(slug or "") and (LIBS / slug / "glimpse.db").exists():
        data = LIBS / slug
    else:
        return None
    with closing(store.connect(data)) as db:
        s = {k: v for k, v in db.execute("SELECT key, value FROM settings")}
    name = s.get("name") or "My library"
    folder = HOME / (s.get("folder") or name)
    return {"slug": slug, "name": name, "niche": s.get("niche", ""), "data": data,
            "raw": folder / "raw", "brand": folder / "brand-kit", "profile": folder / "BRAND.md"}


def everyone():
    slugs = [LEGACY] + (sorted(d.name for d in LIBS.iterdir() if d.is_dir()) if LIBS.is_dir() else [])
    return sorted(filter(None, map(get, slugs)), key=lambda p: p["name"].lower())


def pick(slug=None):
    """The client a command means: the one named, or the only one there is."""
    if slug:
        p = get(slug)
        if not p:
            raise SystemExit(f"No client '{slug}'. Clients: {', '.join(c['slug'] for c in everyone()) or 'none yet'}")
        return p
    clients = everyone()
    if len(clients) == 1:
        return clients[0]
    if not clients:
        raise SystemExit('No clients yet. Add one: uv run glimpse.py new "Client name" --niche spa')
    raise SystemExit("Pick a client with --project: " + ", ".join(c["slug"] for c in clients))


def _has_files(db_path):
    if not db_path.exists():
        return False
    with closing(store.connect(db_path.parent)) as db:
        return db.execute("SELECT 1 FROM files LIMIT 1").fetchone() is not None


# ---------- uploads ----------
def destination(project, kind, rel, size):
    """Where an uploaded file goes, and whether the same file (name and size) is already there.
    Footage lands in raw/<today>/, keeping the folders it was dropped with; the kit in brand-kit/."""
    parts = Path(rel).parts
    if not parts or Path(rel).is_absolute() or any(p in (".", "..") or p.startswith(".") for p in parts):
        raise ValueError(f"Not a file name Glimpse accepts: {rel}")
    if kind == "raw":
        root = project["raw"] / date.today().isoformat()
        if not media.kind_of(parts[-1]):
            raise ValueError(f"{parts[-1]} is not a photo, video or audio file")
    elif kind == "brand":
        root = project["brand"]
        if Path(parts[-1]).suffix.lower() not in BRAND_TYPES:
            raise ValueError(f"{parts[-1]}: the brand kit takes PDFs, images, fonts and text files")
    else:
        raise ValueError(f"Unknown upload kind: {kind}")
    path = root.joinpath(*parts)
    n = 1
    while path.exists():
        if path.stat().st_size == size:
            return path, True
        n += 1  # a different file with the same name: keep both
        path = path.with_name(f"{Path(parts[-1]).stem} ({n}){path.suffix}")
    return path, False


async def save(path, chunks, size):
    """Write an upload in pieces. A cut-off upload never ends up looking like a whole file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")  # media.kind_of ignores .part, so indexing skips it
    written = 0
    try:
        with open(part, "wb") as f:
            async for chunk in chunks:
                f.write(chunk)
                written += len(chunk)
        if size is not None and written != size:
            raise ValueError(f"{path.name} arrived incomplete ({written} of {size} bytes)")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return written


def brand_files(project):
    folder = project["brand"]
    if not folder.is_dir():
        return []
    return [{"name": p.relative_to(folder).as_posix(), "size": p.stat().st_size}
            for p in sorted(folder.rglob("*")) if p.is_file() and not p.name.startswith(".")]


def is_local(host, origin=None):
    """Only this Mac's own pages may use Glimpse: blocks other websites and DNS-rebinding tricks."""
    def name(url):
        try:
            return urlsplit(url).hostname
        except ValueError:
            return None
    return name("//" + (host or "")) in LOCAL and (origin is None or name(origin) in LOCAL)
