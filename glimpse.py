"""Glimpse: a local AI media library, one library per client.

  uv run glimpse.py new "Acme Spa" --niche spa      # a client: its library, footage and brand-kit folders
  uv run glimpse.py serve                           # open http://127.0.0.1:8765, drop footage and the brand kit in
  uv run glimpse.py up --open                       # the same, in the background; does nothing if it's already running
  uv run glimpse.py index -p acme-spa [folder]      # scan the client's raw folder, or any folder, into its library
  uv run glimpse.py find "close-up of a facial" -p acme-spa --label vertical --json   # for Claude and scripts
  uv run glimpse.py labels -p acme-spa              # every label and how many files have it
  uv run glimpse.py teach -p acme-spa "gift card" "a hand holding a gift card at the front desk"
  uv run glimpse.py brand -p acme-spa               # the brand kit's files and where BRAND.md goes
  uv run glimpse.py projects                        # every client
--project / -p can be left out when there is only one client.
While the app runs, `find` asks it, so the search model is already loaded and answers come back at once.
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PORT = 8765


def main():
    ap = argparse.ArgumentParser(prog="glimpse", description="Local AI media library")
    sub = ap.add_subparsers(dest="cmd", required=True)
    new = sub.add_parser("new", help="add a client")
    new.add_argument("name")
    new.add_argument("--niche", default="", help="e.g. spa, restaurant, gym; picks the starting labels")
    sub.add_parser("projects", help="list every client")
    sub.add_parser("serve", help="start the app on this Mac").add_argument("--port", type=int, default=PORT)
    up_ = sub.add_parser("up", help="start the app in the background unless it is already running")
    up_.add_argument("--open", action="store_true", help="also open it in the browser")
    index = sub.add_parser("index", help="scan a folder (default: the client's raw folder) into the client's library")
    index.add_argument("folder", nargs="?")
    find = sub.add_parser("find", help="search the library; prints file paths and the matching moments")
    find.add_argument("query", nargs="?", default="", help="describe the shot, or words someone said")
    find.add_argument("--label", help="only files with this label, e.g. vertical")
    find.add_argument("--person", type=int, help="only files with this person (id from the app)")
    find.add_argument("--limit", type=int, default=10)
    find.add_argument("--json", action="store_true", help="machine-readable output")
    sub.add_parser("labels", help="list every label and how many files have it")
    teach = sub.add_parser("teach", help="make an AI label: files that look like the description get it")
    teach.add_argument("name")
    teach.add_argument("prompt", help="what it looks like on camera")
    teach.add_argument("--kind", choices=["about", "shot"], default="about")
    sub.add_parser("brand", help="the client's brand kit files and brand profile")
    tk = sub.add_parser("takes", help="the footage split into takes (A-roll, B-roll), best match first for a query")
    tk.add_argument("query", nargs="?", default="", help="describe the shot, or words someone said")
    tk.add_argument("--kind", choices=["A", "B"], help="A: someone in frame talking; B: the rest")
    tk.add_argument("--use", choices=["yes", "voiceover", "no", "unchecked"],
                    help="only takes ready to use, picture only (words unclear: under a voiceover), not usable, or not checked")
    tk.add_argument("--best", action="store_true", help="ready takes first, then picture only, the best of each first")
    tk.add_argument("--like", type=int, metavar="TAKE", help="only takes that look like this one (its id)")
    tk.add_argument("--check", action="store_true",
                    help="check every take again: eyes on the lens, faces sharp, words clear")
    tk.add_argument("--split", type=int, nargs="*", metavar="TAKE",
                    help="give each stretch of a group take where everyone looks at the lens a take and clip of its own; "
                         "with take ids, only those, one person in frame included")
    tk.add_argument("--label", help="only takes with this label")
    tk.add_argument("--person", type=int, help="only takes with this person (id from the app)")
    tk.add_argument("--limit", type=int, default=20)
    tk.add_argument("--json", action="store_true", help="machine-readable output")
    tk.add_argument("--rebuild", action="store_true", help="split every file again (reviewed takes are kept)")
    tk.add_argument("--load", metavar="SHOTLOG", help="replace takes with a reviewed shot log (footage-logger JSON)")
    tk.add_argument("--cut", action="store_true", help="cut every take not marked unusable into its own full-quality clip")
    for p in (index, find, sub.choices["labels"], teach, sub.choices["brand"], tk):
        p.add_argument("--project", "-p", help="the client's slug (see `projects`)")
    args = ap.parse_args()

    import projects
    if args.cmd == "new":
        try:
            p = projects.create(args.name, args.niche)
        except ValueError as e:
            raise SystemExit(str(e))
        print(f"Added {p['name']} ({p['slug']}). Footage goes in {p['raw']}, the brand kit in {p['brand']}.")
        return
    if args.cmd == "projects":
        for p in projects.everyone():
            print(f"{p['slug']:24} {p['name']}  ({p['niche'] or 'no niche'})  raw: {p['raw']}")
        return
    if args.cmd == "serve":
        return serve(args.port)
    if args.cmd == "up":
        return up(args.open)
    p = projects.pick(args.project)
    if args.cmd == "brand":
        print(f"{p['name']}\n  brand kit: {p['brand']}")
        for f in projects.brand_files(p):
            print(f"    {f['name']}  ({f['size'] // 1024} KB)")
            if f["name"].lower().endswith(".pdf"):
                for page in _pdf_pages(p["brand"] / f["name"], p["data"] / "brand-pages" / f["name"]):
                    print(f"      {page}")
        print(f"  profile:   {p['profile']} ({'written' if p['profile'].is_file() else 'not written yet'})")
        return
    if args.cmd == "index":
        import indexer
        indexer.scan(args.folder or p["raw"], p["data"])
        return

    import store
    import tagger
    db = store.connect(p["data"])
    if args.cmd == "teach":
        tagger.teach(db, p["data"], " ".join(args.name.split()), " ".join(args.prompt.split()), args.kind)
        n = db.execute("SELECT COUNT(*) FROM tags WHERE tag=? AND source != 'hidden'", (args.name,)).fetchone()[0]
        print(f"{args.name}: on {n} file{'s' * (n != 1)}")
        if not n:  # labels compete for each frame, so a near-twin of an existing label wins nothing
            print("None yet: the shot may not be in the footage, or a label you already have covers it "
                  "(see `labels`; rename that one instead). Describe it the way it looks on camera.")
        return
    if args.cmd == "takes":
        return _takes(args, db, p)
    if args.cmd == "labels":
        tagger.vocab(db)
        db.commit()
        for r in db.execute("SELECT tag, MIN(kind) AS kind, COUNT(*) AS n FROM tags "
                            "WHERE source != 'hidden' GROUP BY tag ORDER BY kind, n DESC"):
            print(f"{r['n']:4}  {r['tag']}  ({r['kind']})")
        return
    query = {"p": p["slug"], "q": args.query, "tag": args.label, "person": args.person, "limit": args.limit}
    hits = _ask_app("/api/search?" + urllib.parse.urlencode({k: v for k, v in query.items() if v not in (None, "")}))
    if hits is None:  # the app isn't running: search here (loads the search model, a few seconds)
        import search
        hits = search.search(db, args.query, args.person, args.label, args.limit)
    if args.json:
        print(json.dumps(hits, indent=1, ensure_ascii=False))
    for i, h in enumerate([] if args.json else hits, 1):
        s = h["specs"]  # the file's own resolution, not the stored preview's
        facts = [_clock(h["duration"]) if h["duration"] else None, s["width"] and f"{s['width']}x{s['height']}",
                 s["rate"], s["codec"], s["camera"], s["filmed"] and f"filmed {s['filmed']}"]
        print(f"{i}. {h['path']}  ({', '.join([h['kind']] + [x for x in facts if x])})")
        if h["moments"]:
            print("   moments: " + " · ".join(
                f"{_clock(m['t'])} {m['why']}" + (f' "{m["text"]}"' if m.get("text") else "") for m in h["moments"]))
        if h["offer"]:
            print(f'   offer: "{h["offer"]}"')
        print("   labels: " + ", ".join(t["tag"] for t in h["tags"]))
    if not hits and not args.json:
        print("Nothing found.")


def serve(port):
    import uvicorn

    import ai
    import indexer
    import projects
    import server
    import store
    ai.clip()  # load the search model now so the first search is instant
    for p in projects.everyone():
        db = store.connect(p["data"])
        indexer.refresh_vectors(db, p["data"])
        db.close()
    print(f"Glimpse is running at http://127.0.0.1:{port}  (Ctrl+C to stop)")
    uvicorn.run(server.app, host="127.0.0.1", port=port, log_level="warning")


def _pdf_pages(pdf, out):
    """The PDF's pages as PNGs, so Claude can read the guide; rendered once and again only when the PDF changes."""
    pages = sorted(out.glob("page-*.png"))
    if pages and pages[0].stat().st_mtime >= pdf.stat().st_mtime:
        return pages
    for old in pages:
        old.unlink()
    run = subprocess.run(["swift", str(Path(__file__).with_name("pdfpages.swift")), str(pdf), str(out)],
                         capture_output=True, text=True)
    if run.returncode:
        print(f"      (couldn't render the pages: {run.stderr.strip()[-300:]})")
    return sorted(out.glob("page-*.png"))


def _ask_app(path, timeout=30):
    """JSON from the running app, or None when it isn't running."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=timeout) as r:
            return json.load(r)
    except (urllib.error.URLError, OSError, ValueError):
        return None


def up(open_it):
    url = f"http://127.0.0.1:{PORT}"
    if _ask_app("/api/projects", timeout=2) is None:
        import store
        store.DATA.mkdir(exist_ok=True)
        log = store.DATA / "serve.log"
        with open(log, "ab") as out:  # its own session, so it keeps running after this command (and Claude's shell) ends
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "serve", "--port", str(PORT)],
                             stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        for _ in range(240):  # the search model loads before the app answers
            time.sleep(0.5)
            if _ask_app("/api/projects", timeout=2) is not None:
                break
        else:
            raise SystemExit(f"Glimpse didn't start. Last lines of {log}:\n" + "".join(log.read_text().splitlines(True)[-15:]))
    print(f"Glimpse is running at {url}")
    if open_it:
        subprocess.run(["open", url], check=False)


def _takes(args, db, p):
    import takes
    if args.load:
        loaded, missing = takes.load_log(db, p["data"], json.loads(Path(args.load).read_text()))
        print(f"Loaded reviewed takes for {loaded} files." + (f" Not in the library: {', '.join(missing)}" if missing else ""))
        print(f"Cut {takes.cut_good(db, p['data'], say=print)} takes into their own clips.")
        return
    if args.cut:
        print(f"Cut {takes.cut_good(db, p['data'], say=print)} takes into their own clips (in {p['data'] / 'takes'}).")
        return
    if args.split is not None:
        import checks
        print(f"Split off {takes.split_groups(db, args.split)} takes where everyone looks at the lens.")
        checks.score_takes(db, p["data"])
        print(f"Cut {takes.cut_good(db, p['data'], say=print)} takes into their own clips.")
        return
    if args.check:
        import checks
        checks.look_missing(db, p["data"], log=print)
        checks.speech_missing(db, p["data"], log=print)
        print(f"Checked {checks.score_takes(db, p['data'])} takes.")
        counts = {}
        for h in takes.search(db, limit=100000):
            counts[h["verdict"]] = counts.get(h["verdict"], 0) + 1
        print(", ".join(f"{counts.get(v, 0)} {name}" for v, name in (("ready", "ready"), ("voiceover", "picture only"), ("no", "not usable"))))
        return
    built = takes.build_missing(db, p["data"], rebuild=args.rebuild)
    if args.rebuild:
        print(f"Split {built} files again. Cut {takes.cut_good(db, p['data'], say=print)} takes into their own clips.")
        return
    query = {"p": p["slug"], "q": args.query, "kind": args.kind, "use": args.use, "tag": args.label,
             "person": args.person, "limit": args.limit, "sort": "best" if args.best else None, "like": args.like}
    hits = _ask_app("/api/takes?" + urllib.parse.urlencode({k: v for k, v in query.items() if v not in (None, "")}))
    if hits is None:
        hits = takes.search(db, args.query, args.kind, args.use, args.person, args.label, args.limit,
                            sort="best" if args.best else None, like=args.like)
    if args.json:
        print(json.dumps(hits, indent=1, ensure_ascii=False))
        return
    for i, h in enumerate(hits, 1):
        use = {"ready": "ready", "voiceover": "picture only", "no": "NOT usable"}[h["verdict"]] + (f" ({h['reason']})" if h["reason"] else "")
        print(f"{i}. take {h['id']}  {h['path']}  {_clock(h['start'])}-{_clock(h['stop'])}  {h['kind']}-roll, {use}"
              + (f", best at {_clock(h['t'])}" if args.query else ""))
        print("   " + "; ".join(x for x in (h["about"], h["notes"] and h["notes"] not in (h["reason"] or "") and h["notes"],
                                         ", ".join(h["labels"])) if x))
        if h["said"]:
            print(f'   said: "{h["said"][:160]}"')
    if not hits:
        print("Nothing found.")


def _clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


if __name__ == "__main__":
    main()
