# Persistent memory and data design

## What exists

SQLite on disk survives restarts. RAM holds temporary work. Model weights store pretrained parameters. An embedding index supports retrieval. These stores have different lifecycles.

At the original baseline, store.py creates files, frames, segments, settings, people, faces, tags, labels and label_rules. Embeddings live in SQLite blobs. Frame and face images live on disk. Tags use auto, user and hidden states. A normal tag refresh respects hidden and user rows. File replacement is a separate path with cascade risk. A missing source during a scan can currently remove indexed records. Never recommend deleting data/ as a routine upgrade.

## Desired memory categories

| Category | Stored evidence | Example use |
| --- | --- | --- |
| Semantic | Frame, text and audio embeddings keyed to time ranges | Retrieve a visually similar shot |
| Episodic | Search, selection and export events | Resume yesterday’s project |
| Preference | Explicit defaults and reversible inferred ranking weights | Prefer wide shots within a project |
| Correction | Original prediction, edit, scope and revision | Keep a manually rejected tag hidden |
| Project | Brief, glossary, brand references and access boundaries | Interpret a term in context |
| Usage | Asset revision, segment, edit and publication evidence | Distinguish rendered from confirmed published |

## Proposed durable records

- **Asset** holds a stable ID and library ID. **Source revision** holds the digest, byte count, original facts and time base. **Location** holds drive ID, relative path and availability. A filesystem path is insufficient identity.
- **Segment** holds a source revision and start/end time. **Prediction** has its own ID, segment, field, value, model digest, prompt version and evidence time. Store a new version when analysis changes.
- **Override** references the asset or segment, scope, field, replacement or suppression, actor, time and prior revision. Enforce project boundaries. A human deletion remains meaningful even when a new model independently proposes that label.
- **Derived index** records embedding family, dimensionality, normalization and source digest. Rebuild incompatible vectors side by side before swapping. Keep SQLite until measured bottlenecks justify LanceDB or another index.
- **Feedback, usage and job records** include event IDs, source versions, operation state and a deduplication key. Do not treat repeated retries as multiple exports.

## Resolution and migration

For a field, first apply the active project override, then the library override, then the current prediction. Suppression means hide. Undo restores the previous decision. Do not automatically carry a correction to unrelated content at the same path. Ambiguous segment remaps require review. A preference can rerank results but may never reverse an explicit edit.

Before migration, back up the database consistently with its WAL and associated files. Test migration against a copy, compare record counts and override values, then rehearse restore. Keep the old index until validation succeeds. Keep original media read-only. Distinguish an inaccessible mount, a moved source, a failed read and a confirmed deletion. Reconnection should restore access without re-embedding unchanged content.

## Learning without training

Retrieve prior approved examples from the same scope and use them as ranking or prompt context. Give corrections higher weight than clicks. Expose why a recommendation changed and allow opt-out, deletion and reset. Keep customer examples isolated. Shared training requires a separately authorized, reviewable dataset.
