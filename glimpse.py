"""Glimpse: a local AI media library.

  uv run glimpse.py index ~/Movies/MyFootage   # scan a folder (run again any time to pick up changes)
  uv run glimpse.py serve                      # open http://127.0.0.1:8765
  uv run glimpse.py find "close-up of a facial" --label vertical --json   # for Claude and scripts
  uv run glimpse.py labels                     # every label and how many files have it
"""
import argparse
import json


def main():
    ap = argparse.ArgumentParser(prog="glimpse", description="Local AI media library")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("index", help="scan a folder and index its photos, videos and audio") \
        .add_argument("folder")
    sub.add_parser("serve", help="start the search app on this Mac") \
        .add_argument("--port", type=int, default=8765)
    find = sub.add_parser("find", help="search the library; prints file paths and the matching moments")
    find.add_argument("query", nargs="?", default="", help="describe the shot, or words someone said")
    find.add_argument("--label", help="only files with this label, e.g. vertical")
    find.add_argument("--person", type=int, help="only files with this person (id from the app)")
    find.add_argument("--limit", type=int, default=10)
    find.add_argument("--json", action="store_true", help="machine-readable output")
    sub.add_parser("labels", help="list every label and how many files have it")
    args = ap.parse_args()

    if args.cmd in ("find", "labels"):
        import search
        import store
        import tagger
        db = store.connect()
        if args.cmd == "labels":
            for r in db.execute("SELECT tag, MIN(kind) AS kind, COUNT(*) AS n FROM tags "
                                "WHERE source != 'hidden' GROUP BY tag ORDER BY kind, n DESC"):
                print(f"{r['n']:4}  {r['tag']}  ({r['kind']})")
            return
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
        if not hits:
            print("Nothing found.")
        return
    if args.cmd == "index":
        import indexer
        indexer.scan(args.folder)
    else:
        import uvicorn

        import ai
        import indexer
        import server
        import store
        ai.clip()  # load the search model now so the first search is instant
        db = store.connect()
        indexer.refresh_vectors(db, store.DATA)
        db.close()
        print(f"Glimpse is running at http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
        uvicorn.run(server.app, host="127.0.0.1", port=args.port, log_level="warning")


def _clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


if __name__ == "__main__":
    main()
