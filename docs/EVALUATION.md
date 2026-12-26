# Testing Glimpse

Use generated media or samples with known usage rights. Run in a disposable checkout with an empty index and a sample directory containing no private files. Record source revision, model identifiers, hardware, run settings, timings and failures. Never publish library contents.

## Fast regression checks

```sh
uv sync --frozen
uv run --frozen python test_glimpse.py
uv run --frozen glimpse.py --help
```

On the recovered Phase 2 build also run `uv run --frozen python test_vision.py`. This simulates the model. To exercise live inference, index the sample directory first and run `uv run --frozen glimpse.py vision "$SAMPLE_DIR" --samples 1` with the configured local model. Check stored fields against the image, repeat to confirm a cache hit, then stop the model server and verify an actionable error on a new image.

## Reproduce the earlier smoke test

The original fixture generator did not survive the workspace reset. Rebuild it with a versioned manifest of file IDs, expected answers and time ranges. Keep labels out of filenames.

1. Start with ten distinct sample photographs, including a cat, coffee and an astronaut. Add a byte-identical duplicate, synthetic English speech mentioning a yellow bicycle and a station, a 12-second MP4 showing those three subjects for four seconds each, an AVI transcode, a clipped synthetic tone and a deliberately malformed MP4.
2. Hash originals. Run `uv run --frozen glimpse.py index "$SAMPLE_DIR"`. Expect 15 valid assets and one reported invalid file. Verify previews and audio, then repeat the index. Check counts, hashes and edits.
3. Run `uv run --frozen glimpse.py find "coffee" --json` and repeat for each query. Verify the source video has a relevant moment inside each expected interval. Test both filename-independent visual search and spoken words.
4. Run `uv run --frozen glimpse.py serve`. Open http://127.0.0.1:8765 and verify search, jump-to-time, playback, keyboard navigation, manual tags, hidden predictions and persistence across restart. Confirm offline behavior with cached models.
5. Exercise interruption, bad model output, removed drives and failed conversion. Confirm no original changed and the previous valid index is usable. For Studio, inspect output with ffprobe and play the exported file before recording success.

**Historical evidence.** An earlier sample run with MobileCLIP2 and Whisper reported the expected first result for ten queries covering cat, coffee, rocket, man with camera, galaxies, astronaut, printed text, motorcycle, grass and yellow bicycle. Video hits were at 1, 7 and 11 seconds respectively for cat, coffee and astronaut. This small smoke test was not rerun from Git. It cannot establish general accuracy or Mac performance.

## Proposed release checks

| Measure | Procedure | Initial target |
| --- | --- | --- |
| Hit@5 | Fraction of answerable queries with a relevant result in the first five. Split by industry, language and media type. Keep related takes in the same split. | At least 90% on a representative held-out set |
| Timestamp accuracy | Distance to nearest correct interval, zero inside. Report missed queries separately. | Mean under two seconds for matched queries |
| Latency | Time warm searches from submission to displayed results. Report cold start, p50 and p95 with library size. | Warm median under one second on the target Mac |
| False positives | Count incorrect tags and confident results on queries with no valid match. Review by category. | Set cutoffs on validation data before the held-out run |
| Preservation | Compare hashes, manual edits, rejected tags and usage before and after reindex, restart and migration. | Zero changed originals or lost edits |

For every [roadmap row](FEATURE_ROADMAP.md), record a passing example, a failure case and a reproducible check. Mark unavailable hardware or missing models as untested. Only the owner will perform client validation.
