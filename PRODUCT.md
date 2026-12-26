# Glimpse product vision

<!-- impeccable:product-schema 1 -->

## Platform

A Mac-first local media library with a browser interface and Python CLI. The long-term goal is a personal editing assistant that can find, explain and reuse footage across projects while the owner retains control of every source file.

## Users

- A creator wants to find a shot remembered by appearance or a line remembered by meaning.
- An editor needs precise moments, source references, alternative takes and an editable sequence.
- A production team wants to know what is unusable or missing while still on location.
- An agency needs distinct projects, permissions, vocabularies and usage records across brands.
- A coding or editing assistant needs documented commands and machine-readable results.

## Product promise

A creator plugs in a drive, chooses a folder and starts browsing while analysis continues. Later they ask for an unused close-up, hear the matching line, correct a label and reuse the segment. After a restart or model change the correction still wins. When an original is offline, the catalogue identifies the drive to reconnect. This describes the intended experience. [Progress](docs/PROGRESS.md) separates current behavior from plans.

## What makes the product useful

1. **Find moments.** Combine visual similarity, speech, text, labels, source facts and eventually sound. Explain why a result matched and open at the right time.
2. **Reuse work.** Match scripts to existing footage, show previous use and list the missing shots before a reshoot.
3. **Respect creative judgment.** Let users correct, undo, compare and approve. Treat A-roll, B-roll, hooks and best takes as project-dependent roles.
4. **Work anywhere.** Users can start with local folders, external drives and a single machine. Make network services optional.

## Design for a general audience

The original product fit one vertical. New defaults must work for interviews, sport, travel, education, products, events and personal archives. Do not assume faces, English audio, vertical phone footage, promotions or even a video track. Keep domain-specific templates opt-in and scoped to the selected library. Preserve existing user labels through migration.

## Product areas

| Area | Responsibility |
| --- | --- |
| Library | Import references, previews, collections, offline drives and backups |
| Search | Retrieve and explain file and moment matches |
| Inspector | Surface technical defects, duplicate files and shoot coverage |
| Memory | Keep corrections, preferences, history and project boundaries |
| Studio | Match a brief, assemble candidate sequences and export copies |
| Agent | Offer constrained tools to people and software assistants |
| Engine | Schedule analysis, manage model lifecycles and record evidence |

These are product responsibilities. They can live in a single application.

## Future distribution

Start with a local application. Validate repeat use and cost per indexed hour before pricing. Explore optional paid desktop workflows, then hybrid compute, managed storage and team plans. Chargeable cloud operations should show purpose, data transferred, quota and likely cost before use. A later mobile companion can search cached results and index selected photos within thermal and battery limits. No launch date, price, provider or training budget is committed.

See the [full roadmap](docs/FEATURE_ROADMAP.md) and [delivery sequence](docs/IMPLEMENTATION_PLAN.md).
