# Architecture and interfaces

## Current application

The table covers the original modules. `projects.py`, `takes.py`, `checks.py`, `faces.swift` and `pdfpages.swift` came later: see What's where in the [README](../README.md).

The Mac runs a Python process for indexing and a loopback FastAPI server for the browser. The native source files stay in place. The browser opens a local address, and the CLI returns paths, timestamps, specs, tags and evidence.

| File | Responsibility | Extension boundary |
| --- | --- | --- |
| glimpse.py | index, serve, find, labels | Keep flags and automation output stable. |
| indexer.py | Walk folders, skip unchanged size and mtime, generate previews, run models, assign groups and refresh tags | Stage replacements, detect unavailable volumes and checkpoint jobs. |
| media.py | Probe metadata, orient stills, sample video, extract audio and encode playback copies | Preserve source time units and make codec selection capability-aware. |
| ai.py | MobileCLIP2-S2, faster-whisper, Opus-MT, YuNet and SFace | Give each provider its own version, availability and resource budget. |
| store.py | SQLite database with foreign keys, WAL and vector blobs | Migrate safely. Keep feedback durable when rebuilding derivatives. |
| tagger.py | Prompt vocabulary, frame voting, source metadata, name rules and manual edits | Move vertical-specific prompts into optional templates. |
| search.py | Rank visual results with speech, tag and filename boosts, plus person and label filters | Keep match evidence per modality and validate retrieval separately from generation. |
| server.py and static/ | Browser endpoints, media serving, previews, label and person editing | Named keyboard-accessible controls and shareable local search state. |

### Retrieval in practice

For a query such as “a camera on a tripod”, resolve explicit person and tag filters, embed the visual text in the same space as stored frames and rank the strongest frames per file. Add matches from speech, translated lines, filenames and visible tags. Return moments with reasons. A textual match can move the primary seek point. Current scores are ranking values, not calibrated confidence. Inspect search.py before changing weights.

### CLI contract for agents

```sh
uv run --frozen glimpse.py find "a camera on a tripod" --limit 5 --json
uv run --frozen glimpse.py find --label vertical --json
uv run --frozen glimpse.py labels
```

Read file identity, path, duration, primary time, moments, labels and technical specs from actual output. Verify the file exists before handing it to the editor. Baseline empty JSON output can contain an extra human message. Add a machine-readable regression test before making this a tool dependency. Keep all times in seconds relative to the original. For variable frame rate media, avoid inferring source timestamps from nominal fps.

### Planned tools

Begin with read-only search, get transcript, find similar clips, inspect quality and report shot coverage. Add collection changes, storyboard drafts and segment exports with typed inputs, time bounds, source IDs, dry-run behavior and deduplication keys. Keep filesystem writes inside a chosen output root. CLI, MCP and editor adapters should invoke the same domain functions. Exchange shot logs with source references, in/out seconds, role, subject, framing and sound cues. Validate import and relink in the actual target editor before claiming support.

### Failure handling

Missing model → show setup steps and retain metadata search. Invalid response → preserve prior captions. Missing drive → keep the catalogue and request reconnection. A corrupt clip → record the reason and continue. Interrupted write → restore the last committed item. This is the target contract. Several paths still require implementation.
