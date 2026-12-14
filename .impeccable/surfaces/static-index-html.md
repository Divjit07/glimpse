---
version: 1
slug: "static-index-html"
primary_target: "static/index.html"
related_targets: ["static/app.css","static/app.js"]
---

# Glimpse library screen

Scope: the whole app screen (search, filters, results grid, file label panel with player and transcript, labels manager). Mode: Operate.
Audience and task: Claude (director skill) finding shots by description, label, person or speech, through URLs and named controls; the owner and an editor browsing, checking and correcting labels.
Constraints: local only, no login; works offline; every view reachable by URL (?q, label, person, file, view=labels); keyboard and accessibility tree complete; reduced motion respected.
Chosen direction: Ingredient Label (the user's pick from the roll). Memorable moment: a clip's label panel prints its "Contains" list, strongest label first, each bar filling to its real share of frames.

## Direction contract

THESIS: Every clip reads like a skincare product label: what it contains, how much, and its specs, listed plainly. It refuses the dark media-library default (grey panels, blue accent, glowing thumbnails).
OWN-WORLD: White label stock on a warm grey ground (#EDEDEA), black ink and 1px black rules, one amber-glass colour (#8A4B1F) for the label band, strength bars and selection. One neo-grotesque (Archivo, self-hosted) at every size, tabular figures, square corners, hairline dividers, no shadows but a soft one on lifted cards.
STORY: The visitor types what they need, sees matching clips with the moment that matched, opens one to read its label (contains, details, people, what was said), plays it from that moment, and fixes or adds labels in place. Claude does the same by URL and the find command.
FIRST VIEWPORT: White top bar with the Glimpse wordmark and one large square search field holding the result count. Under it a filter strip of square label chips grouped by kind and round people faces. Left: a tight 5-column grid of clip plates (true orientation inside a fixed 4:5 plate, name and length under a black rule). Right (420px): the label panel for the open clip, amber band on top, player, Contains with share bars, Details, People, Your labels, Transcript. With no clip open, the panel shows the library's own label. Primary action: the search field.
FORM: Ingredient Label, IMPECCABLE'S PICK card (my top grounded candidate), chosen by the user over the rolled Beauty Pages; seed: seed:ff43d872fc12f591.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
