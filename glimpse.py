"""Glimpse: a local AI media library.

  uv run glimpse.py index ~/Movies/MyFootage   # scan a folder (run again any time to pick up changes)
  uv run glimpse.py serve                      # open http://127.0.0.1:8765
  uv run glimpse.py find "close-up of a bird" --label vertical --json   # for Claude and scripts
  uv run glimpse.py labels                     # every label and how many files have it
"""
import argparse
import json


def main():
    ap = argparse.ArgumentParser(prog="glimpse", description="Local AI media library")
    sub = ap.add_subparsers(dest="cmd", required=True)
    index = sub.add_parser("index", help="scan photos, videos and audio")
    index.add_argument("folder")
    index.add_argument("--quick", action="store_true", help="previews and metadata only, no AI models")
    sub.add_parser("serve", help="start the search app on this Mac") \
        .add_argument("--port", type=int, default=8765)
    find = sub.add_parser("find", help="search the library; prints file paths and the matching moments")
    find.add_argument("query", nargs="?", default="", help="describe the shot, or words someone said")
    find.add_argument("--label", help="only files with this label, e.g. vertical")
    find.add_argument("--person", type=int, help="only files with this person (id from the app)")
    find.add_argument("--limit", type=int, default=10)
    find.add_argument("--json", action="store_true", help="machine-readable output")
    sub.add_parser("labels", help="list every label and how many files have it")
    import vision
    visual = sub.add_parser("vision", help="describe indexed frames with local Ollama")
    visual.add_argument("folder")
    visual.add_argument("--model", choices=vision.MODELS, default=vision.MODELS[0])
    visual.add_argument("--samples", type=int, default=3, help="maximum saved frames per file (1-24)")
    args = ap.parse_args()
    if args.cmd == "vision":
        try:
            vision.scan(args.folder, args.model, args.samples)
        except (ValueError, KeyError, OSError, vision.http.client.HTTPException) as exc:
            raise SystemExit(f"Vision stopped. Check the local Ollama app. {exc}") from exc
        return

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
            print("   labels: " + ", ".join(t["tag"] for t in h["tags"]))
        if not hits and not args.json:
            print("Nothing found.")
        return
    if args.cmd == "index":
        import indexer
        indexer.scan(args.folder, quick=args.quick)
    else:
        import uvicorn

        import ai
        import indexer
        import server
        import store
        db = store.connect()
        indexer.refresh_vectors(db, store.DATA)
        db.close()
        print(f"Glimpse is running at http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
        uvicorn.run(server.app, host="127.0.0.1", port=args.port, log_level="warning")


def _clock(seconds):
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


if __name__ == "__main__":
    main()
