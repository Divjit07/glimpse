# The 45-feature roadmap

Feature numbers are permanent identifiers. They do not indicate sequence or readiness. See [delivery milestones](IMPLEMENTATION_PLAN.md) for dependencies and [progress](PROGRESS.md) for the current checkout.

**Baseline** means the feature has an implementation on main, with the limits stated here. **Partial** means main has only part of the workflow. **Prototype** refers to earlier local work outside main, which must be recovered or recreated and verified. **Planned** means no end-to-end implementation has been established. Acceptance tests below describe the desired behavior, not reported results.

## Search, reuse and production

| ID | Capability | State | What must work |
| --- | --- | --- | --- |
| 01 | Multimodal search | Baseline | Find a file by visual description, spoken words, translated text, filename or tag. Return relevant moments and match reasons. Sound and OCR are separate extensions. |
| 02 | Search by reference image | Partial | More like this finds takes that look like a chosen take. Still to do: accept a still or library frame, rank visually similar clips and jump to the best matching frame. A local trial used indexed frames only. |
| 03 | Script-to-footage matching | Prototype | Return ranked alternatives per script line with source ranges and an explicit gap when nothing fits. |
| 04 | Automatic B-roll recommendations | Planned | Suggest cutaways aligned with narration, respecting duration, project, orientation and reuse limits. |
| 05 | Content reuse intelligence | Prototype | Record source identity, in/out points and project for each use. Distinguish local exports, imported edits and confirmed publication. |
| 06 | Shoot quality inspector | Partial | Report unreadable files, blur, shake, exposure, clipping, missing tracks, freezes and silence at times. Current indexing logs some decode failures. |
| 07 | Best-take detection | Partial | Takes are checked for eyes, focus and words and sorted best first. Still to do: group alternate takes of a line. Show technical reasons and let an editor choose a different winner. |
| 08 | Smart clip boundaries | Partial | Takes start and stop at shot changes and between sentences. Still to do: suggest clean entry and exit around actions, scene cuts or sentences with adjustable handles. Even frame sampling is insufficient. |
| 09 | Dynamic collections | Partial | Save compound filters, refresh on import and keep manual exceptions. Existing label filters are the starting point. |
| 10 | Intelligent storage management | Prototype | Group exact duplicates by size and digest, show near duplicates separately and report recoverable bytes without deleting originals. |
| 11 | Search disconnected drives | Partial | Retain searchable previews, identify the absent volume and relink without duplicates. Only cached previews and missing-file handling exist today. |
| 12 | Creative memory | Partial | Preserve human edits through rescans and learn reversible preferences scoped to the project. Current manual labels cover only the first steps. |
| 13 | Brand intelligence and Brandie | Partial | Each client has its own brand kit and brand profile. Still to do: import an approved guide or reference images into one project. Explain colour, framing and style matches without leaking across brands. |
| 14 | Missing-shot detection | Prototype | Compare a brief with available coverage. Mark uncertain or absent shots for review and export a reshoot list. |
| 15 | Content repurposing | Planned | Propose standalone excerpts, hooks and captions with source timecodes and surrounding context. |
| 16 | Natural-language editing | Planned | Parse a request into duration, format, shot and ordering constraints. Preview an editable plan before rendering. |
| 17 | Camera and audio synchronization | Planned | Match overlapping tracks, estimate offset and drift and allow manual correction. Flag weak alignment. |
| 18 | CLI, MCP and editor integrations | Partial | Preserve the existing CLI, version JSON output, expose bounded MCP tools and round-trip a timeline through an editor. |

## Visual and audio analysis

| ID | Capability | State | What must work |
| --- | --- | --- | --- |
| 19 | Object-level search | Planned | Return an object location and time span, with samples supporting attributes such as colour. A clip tag alone is insufficient. |
| 20 | Object tracking | Planned | Select a subject, follow it across frames and surface occlusion, cuts or uncertain regions for correction. |
| 21 | Text search inside footage | Planned | Index visible text, language, location and time. Retrieve a slide never read aloud. |
| 22 | Intelligent aspect conversion | Planned | Keep the selected subject and safe areas visible through a reframed sequence. A letterboxed preview does not complete this. |
| 23 | Thumbnail selection | Planned | Rank alternative frames by sharpness, visibility, framing and room for text. Let users pin a thumbnail. |
| 24 | Cinematography analysis | Partial | Identify shot scale and angle, show frame evidence and use temporal analysis for movement. Current labels cover limited shot types. |
| 25 | Visual continuity | Planned | Compare adjacent selects and flag changes in wardrobe, objects, position or light, with both frames available for review. |
| 26 | Colour matching | Planned | Compare a select with a reference, show reversible adjustments and preserve the original colour data. |
| 27 | Environmental sound search | Planned | Retrieve a sound such as rain or applause in the absence of speech, with a playable time range. |
| 28 | Speaker intelligence | Planned | Separate speakers, assign editable aliases and return speaker-specific transcript spans. Face grouping does not identify a voice. |
| 29 | Audio restoration assistant | Partial | Speech is cleaned into a separate voice track, and dropouts or faint sound are flagged. Still to do: diagnose noise, clipping and damaged sections. Preview a separate enhanced track, compare against source and disclose irrecoverable gaps. |
| 30 | Audio asset library | Planned | Catalogue reusable ambience and effects with time ranges, provenance and usage rights. |
| 31 | Speech delivery analysis | Planned | Show pace, pauses, repeated phrases and script deviations on a timeline. Support language-specific review. |

## Creative planning and operations

| ID | Capability | State | What must work |
| --- | --- | --- | --- |
| 32 | Creative director | Planned | Turn a brief into an evidence-backed storyboard, alternatives and missing assets with a review step. |
| 33 | Editing style learning | Planned | Derive pacing and transition preferences from authorized edits. Show sources and provide a reset. |
| 34 | Reverse search finished edits | Planned | Trace exported segments back to original files despite common crops or overlays. Mark uncertain matches. |
| 35 | Story construction | Planned | Suggest alternative narrative sequences with editable shot order and timing, supported by real assets. |
| 36 | Content gap analysis | Planned | Compare current coverage with project goals by category, freshness and quality. Allow the editor to revise goals. |
| 37 | Shot-list generation | Planned | Turn gaps into a practical shoot checklist with priorities, framing and existing alternatives. |
| 38 | Campaign builder | Planned | Propose multiple deliverables from an approved brief, show reuse conflicts and keep publication manual by default. |
| 39 | Virtual folders | Planned | Put an asset in several project views without moving originals or breaking editing links. |
| 40 | Reversible file naming | Planned | Preview aliases and collisions. Any approved physical rename requires a restore map and relink plan. |
| 41 | Editing proxies | Partial | Browser playback proxies exist. Add proxy profiles, verification and reliable relinking to originals for final export. |
| 42 | Media knowledge graph | Planned | Traverse project, shoot, source range, edit and campaign records. Attach verified performance data only when available. |
| 43 | Project reconstruction | Planned | Propose groups from recording times, devices, audio and visual similarity. Review and undo group assignments. |
| 44 | Backup verification | Planned | Verify source and destination manifests, show missing, changed and unreadable files, then demonstrate a restore. |
| 45 | Personal media assistant | Planned | Chain search, review, collection and approved exports through typed tools. Show evidence and an action log. Stop for unavailable sources. |

## First end-to-end demonstration

Use sample material from unrelated domains. Search for an object by sight and a phrase by speech. Correct a tag, restart and rescan. Disconnect the sample drive, locate the result, reconnect, match a three-line script, choose an alternative and export a reversible draft. The second search should show the new usage. A missing shot must remain a gap. Record failures per ID.
