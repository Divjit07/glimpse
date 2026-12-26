---
name: Glimpse
description: A private footage library where every clip reads like a product label.
colors:
  shelf-ground: "#EDEDEA"
  label-stock: "#FFFFFF"
  plate-well: "#E3E2DD"
  ink: "#111111"
  ink-quiet: "#55534F"
  hairline: "#D6D5D0"
  amber-glass: "#8A4B1F"
  amber-wash: "#F5ECE5"
  danger-red: "#A3261B"
  offer-rose: "#A3263F"
  offer-wash: "#F8E7EA"
  shows-green: "#2E6A47"
  shows-wash: "#E8F1EA"
  shot-blue: "#2C5A82"
  shot-wash: "#E7EEF5"
  filmed-ochre: "#7A5810"
  filmed-wash: "#F7EFDB"
  details-graphite: "#4A4844"
  details-wash: "#F1F0EC"
  badge-ink: "rgba(17, 17, 17, .8)"
typography:
  wordmark:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "24px"
    fontWeight: 750
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "28px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.025em"
  search:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "18px"
    fontWeight: 400
  title:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "15px"
    fontWeight: 700
  body:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "tnum"
  label:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1
  caption:
    fontFamily: "Archivo, Helvetica Neue, Helvetica, Arial, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  square: "0px"
  face: "50%"
spacing:
  "1": "4px"
  "2": "6px"
  "3": "8px"
  "4": "10px"
  "5": "12px"
  "6": "16px"
  "7": "24px"
  "8": "28px"
  "9": "32px"
  "10": "48px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.label-stock}"
    rounded: "{rounded.square}"
    padding: "0 16px"
    height: "40px"
  button-quiet:
    backgroundColor: "{colors.label-stock}"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "0 16px"
    height: "40px"
  button-quiet-hover:
    backgroundColor: "{colors.amber-wash}"
  button-danger:
    backgroundColor: "{colors.danger-red}"
    textColor: "{colors.label-stock}"
    rounded: "{rounded.square}"
    height: "40px"
  chip:
    backgroundColor: "{colors.label-stock}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.square}"
    padding: "0 10px"
    height: "32px"
  chip-hover:
    backgroundColor: "{colors.amber-wash}"
  chip-pressed:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.label-stock}"
  input-field:
    backgroundColor: "{colors.label-stock}"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "0 12px"
    height: "40px"
  search-field:
    backgroundColor: "{colors.label-stock}"
    typography: "{typography.search}"
    rounded: "{rounded.square}"
    padding: "0 16px"
    height: "48px"
  clip-plate:
    backgroundColor: "{colors.label-stock}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.square}"
  label-panel:
    backgroundColor: "{colors.label-stock}"
    rounded: "{rounded.square}"
    padding: "0 28px 48px"
    width: "420px"
  status-strip:
    backgroundColor: "{colors.amber-wash}"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "4px 4px 4px 12px"
---

> **Direction for new work.** Keep the existing type, density, keyboard access and media-first layout. Treat historical category names and examples here as legacy styling references. Render label groups from the library configuration, hide empty groups and distinguish human labels, inferred tags and technical facts in text. Show the reason and timestamp of a match. See [PRODUCT.md](PRODUCT.md).


# Design System: Glimpse

## Overview

**Creative North Star: "The Ingredient Label"**

Every clip in Glimpse reads like a product label: what it contains, how much of it, and its specs, printed plainly in black ink on white label stock. The screen is a shelf (warm grey ground) holding labelled plates (the results grid) and, beside it, one open label (the panel) that lists the clip's ingredients strongest first, each with a bar filled to its real share of frames. The interface is dense, flat, and typographic; the footage is the only imagery and the only thing with tone.

The system is built from print devices rather than app chrome: 1px black rules separate every part, square corners everywhere, one neo-grotesque at every size with tabular figures, and a single amber colour that marks the label band, the share bars and the clip that is open. It is a working tool (Operate mode), so information sits close together, controls are named in words, and motion only ever explains a change in the data.

**Key Characteristics:**
- White label stock on a warm grey shelf, black ink, 1px black rules.
- Square corners on everything except faces, which are round.
- One typeface (Archivo, self-hosted, variable 100–900), tabular figures throughout.
- One accent, amber glass, reserved for the band, share bars, matched moments and the open clip.
- Flat surfaces; the only shadow is the soft lift of a hovered plate.
- Motion is GSAP-driven, short, and rests completely under reduced motion.

## Colors

A print palette, ink on stock on shelf. Amber glass marks share, match and the open clip; six muted category hues mark what kind each label is, so a tile can be read at a glance.

### Primary
- **Amber Glass** (amber-glass): the 8px band across the top of the label panel, the Yours category, matched-moment times in result captions and the transcript, the border and inner rule of the open clip's plate, the outline around a selected face, text selection, caret and native `accent-color`.

### Category hues
Each is a deep text colour on its own pale wash, 5.6:1 or better on the wash and on white. They are set per element with `data-c` and read as `--c` and `--c-tint`.
- **Offer Rose** on Offer Wash: the offer, and any line where a deal was said.
- **Amber Glass** on Amber Wash: your own labels (Yours).
- **Shows Green** on Shows Wash: what the clip shows.
- **Shot Blue** on Shot Wash: the shot (close-up, wide…).
- **Filmed Ochre** on Filmed Wash: the date filmed.
- **Details Graphite** on Details Wash: format, sound, people.

### Neutral
- **Label Stock** (label-stock): every surface that carries content: top bar, plates, panel, chips, fields, tables.
- **Shelf Ground** (shelf-ground): the page background, table group rows, the hover wash of icon buttons and the Rename and Describe table actions.
- **Plate Well** (plate-well): the fill behind a thumbnail inside its fixed 4:5 frame, and behind face avatars.
- **Ink** (ink): text, every structural 1px rule (bar bottom, panel left edge, caption top rule, block heading rules, field and chip borders), the primary button fill, pressed chips.
- **Quiet Ink** (ink-quiet): secondary text: meta lines, counts, group names, durations, table headers, inactive nav.
- **Hairline** (hairline): row dividers inside lists and tables, plate borders at rest.
- **Amber Wash** (amber-wash): hover fill for chips, quiet buttons and transcript rows; the background of the sticky status strip; the start colour of the row flash after a label change.
- **Danger Red** (danger-red): destructive buttons, the Delete table action (always red, not only on hover), form error text.

### Night
The same roles in neutral greys with no tint, so footage colour is judged against neutral, as in a grading suite. Set on `<html data-theme="night">` before first paint from the saved choice, else the system setting; the switch in the top bar saves the choice. Every text pair is 4.5:1 or more.
- Shelf Ground #141414, Label Stock #1E1E1E, Plate Well #0F0F0F, Ink #ECEAE6, Quiet Ink #A8A59F, Hairline #333230, Rule #8A8781.
- Amber Glass #E0A06C on Amber Wash #3B2A1D; Danger #F08A7E.
- On-fill (text on Ink or hue fills) #141414 at night, white by day. Rule is Ink by day, so day mode is unchanged.
- Category hues lighten and their washes darken: Offer #F09AAE / #3E2028, Shows #86CFA0 / #1C3326, Shot #8CB9E6 / #1B2C3D, Filmed #E2BE72 / #3A2F17, Details #C8C5BE / #2E2D2A, Yours as Amber.

### Named Rules
**The Category Code Rule.** Colour belongs to the kind of label, and only six hues exist: Offer, Yours (Amber Glass), Shows, Shot, Filmed and Details. A hue marks a label of its kind everywhere (tile tags, filter swatches and pressed chips, share bars, Details rows, Labels-page groups) and nothing else; it is never a surface fill beyond its pale wash behind a tag.

**The Printed Rule.** Structure is drawn with 1px Ink rules; Hairline is only for dividing rows of the same list. Areas are separated by rules, not by grey panels; Shelf Ground appears inside stock only as a table group-row band or a hover wash.

## Typography

**Display Font:** Archivo (with Helvetica Neue, Helvetica, Arial, sans-serif)
**Body Font:** Archivo (same stack)

**Character:** One neo-grotesque at every size, set tight and dark like the type on a product label. Hierarchy comes from size and weight, never from a second family, colour or uppercase tracking.

### Hierarchy
- **Wordmark** (750, 24px, -0.03em): the Glimpse mark in the top bar only.
- **Sidebar title** (700, 22px, 1.15, -0.02em; 18px at 960px and below): Your library.
- **Headline** (700, 28px, 1.1, -0.025em, balanced wrap): the open clip's title in the panel and the Labels view heading.
- **Search** (400, 18px; 16px under 520px): the search input, the primary action.
- **Title** (700, 15px): label-panel block headings (Contains, Details, People, Your labels, Transcript) sitting on a 1px Ink rule, with a 12px Quiet Ink note to the right.
- **Body** (400, 15px, 1.45, tabular figures): default text, transcript lines, nav links (550). Lede and notices cap at 60–68ch.
- **Label** (400, 13px): chips, plate captions (name at 550), meta lines, table headers, field labels, specs terms.
- **Caption** (400, 12px, 1.4): the two-line matched-moment snippet under a plate, block-heading notes, file paths.

### Named Rules
**The One Face Rule.** Archivo is the only typeface. Weight steps are 400, 550, 600, 700, 750; figures are always tabular so durations, counts and percentages align in columns.

## Layout

A three-part operating screen under a sticky 72px top bar (the sidebar button, wordmark, search, views, the day/night switch). On the left a 264px sticky sidebar, Your library, holds the library's summary, every label as a filter row grouped by kind, the faces, and a Details list with the Manage labels button; it scrolls on its own. The panel icon at the far left of the bar, or the [ key, hides and shows it, as in Claude; the choice is remembered. While it is hidden and a filter is on, a 7px Amber square marks the button. The results area pads 24px 32px 64px; plates fill an auto-fill grid with a 216px minimum and 16px gaps. The 420px label panel on the right appears only while a clip is open, and the grid gives up a column to it. Inside the panel, content pads 28px at the sides and the player bleeds edge to edge. Lists are rows of at least 40px divided by hairlines; ingredient rows use a fixed grid of name, 88px bar, 42px figure and one tap-size action column.

Spacing follows a small 4/6/8/10/12/16/24/28/32/48 scale. Touch targets are a 32px token that grows to 44px on coarse pointers.

Responsive behaviour: at 1180px the sidebar narrows to 232px and the panel to 360px with 22px side padding. At 960px the bar wraps (search drops to its own full-width row), the layout collapses to one column, the sidebar becomes a strip above the footage (title, summary and a Filters disclosure chip; while it is closed only the active filter rows show), and the label panel becomes a full-screen fixed sheet when a clip is open. The Labels table turns into stacked rows with inline field names and drops the kind cell, since the group row above already names the kind. At 520px the grid locks to two columns with 10px gaps and the result count hides.

## Elevation & Depth

Flat by default. Depth is drawn with rules and the change from Shelf Ground to Label Stock, not with shadow. Focus and active-field emphasis use a 1px inset Ink ring that doubles the border, not a glow.

### Shadow Vocabulary
- **Plate lift** (`box-shadow: 0 8px 18px -10px rgba(17, 17, 17, .45)` with `translateY(-2px)` and an Ink border): only on a hovered result plate.
- **Inset rule** (`box-shadow: inset 0 0 0 1px` Ink or Amber Glass): focused fields and search, the open plate, the active nav link's 2px underline (`inset 0 -2px 0`).

### Named Rules
**The Lifted Plate Rule.** The plate lift is the one cast shadow in the system and it appears only in response to hover. No resting surface casts a shadow.

## Shapes

Square corners (0px) on every surface, button, chip, field, table and plate. The only curves are faces: person avatars and face filter buttons are full circles (50%) with a 1px Ink border, so people read as people among square labels. Thumbnails keep their true orientation, contained inside a fixed 4:5 frame on a Plate Well fill. Icons are 1.5px-stroke line SVGs at 20px (18px inside icon buttons), round caps and joins.

## Components

### Buttons
Flat ink blocks, square, decisive.
- **Shape:** square (0px), 40px tall (36px inside table rows), 0 16px padding, 14px weight 600.
- **Primary:** Ink fill, On-fill text; hover moves to Button Hover (#2B2A28 by day, #D2CFC9 at night); active nudges down 1px.
- **Quiet:** Label Stock fill with Ink border and text; hover fills Amber Wash.
- **Danger:** Danger Red fill and border.
- **Disabled:** 55% opacity with a progress cursor (used while a label is being taught).
- **Icon button:** tap-size, no border, Quiet Ink icon; hover turns Ink on Shelf Ground.
- **Text link button:** underlined, 3px offset; hover turns Amber Glass.
- **Table action** (Rename, Describe, Delete): visible text buttons in the Labels table, 14px weight 550, Ink, underlined like links (1px, 3px offset), tap-size height, 0 8px padding; hover turns Amber Glass over a Shelf Ground wash. Delete is always Danger Red with a pale red hover wash. Describe appears only on AI labels.

### Chips
- **Style:** square, 1px Ink border, Label Stock fill, 13px, tap-size height, count in Quiet Ink.
- **State:** hover Amber Wash; pressed (`aria-pressed`) inverts to Ink fill, white text. Grouped by kind with a 13px Quiet Ink group name. Face chips are round with a 2px Amber Glass outline when selected.
- **Filters disclosure (≤960px):** a chip with `aria-expanded` that opens the sidebar strip; it fills with Ink when open and its label carries the active count ("Filters (1 on)").

### Sidebar filter rows
- **Group:** a 13px weight-600 group name after an 8px square of the kind's hue, on a 1px Rule; rows below divided by hairlines.
- **Row:** a full-width button, tap-size tall, 6px inset: the label name (14px), a 40px share bar in the kind's hue (files with the label out of all files), and the count right-aligned in 13px Quiet Ink.
- **State:** hover fills the hue's wash; pressed (`aria-pressed`) fills solid in the hue with On-fill text, and its bar turns On-fill on a 30% On-fill track. Clicking a pressed row clears the filter.
- **Faces:** the round face chips wrap below the label groups.

### Cards / Containers (clip plates)
- **Corner Style:** square.
- **Height:** plates stretch to the tallest in their row, so every plate in a row ends on one line.
- **Background:** Label Stock, with the thumbnail on Plate Well in a 4:5 frame.
- **Border:** 1px Hairline at rest, Ink on hover, Amber Glass plus an inset Amber ring when open.
- **Badges on the frame:** the frame size top left (4K, 1080p, 720p, SD, or megapixels for a photo) and the running time bottom right ("Photo" for a photo), 12px weight 600 tabular white on Badge Ink, 8px from the corners.
- **Caption:** the name (550), up to two lines, under a 1px Ink rule (Amber on the open plate); then the spec line in 12px Quiet Ink tabular numerals: the file's own upright size, frame rate (≈ for a variable rate), codec, and "no audio" or the camera; matched moment below in 12px Quiet Ink with the time in Amber Glass 600.
- **Loading:** ghost plates with a 1.2s linear shimmer across the frame.
- **Tile label:** under the caption, a small Details-style list so a clip reads without opening it, between Hairline rules.
  - One row per category, in this order, each only when it has something: Offer, Yours, Shows, Shot, Filmed, Details. Filmed always shows, with "not recorded" when the camera kept no date.
  - The row name sits in a 56px column in 12px Quiet Ink after an 8px square of its hue; on a tile under 200px wide (two to a phone row) it sits above its tags.
  - Up to three 12px tags a row, square, in the row's hue on its wash, then `+N` in Quiet Ink. The label being filtered on moves first and fills solid in its hue.
  - Filmed shows the day ("26 Nov 2026"), not just the month. The Offer row shows the line where the deal was said, in 12px Ink quotes clamped to two lines, in place of the word "offer".
  - Tags are plain text inside the plate's link; they are not separate buttons.

### Inputs / Fields
- **Style:** square, 1px Ink border, Label Stock fill, 40px tall (36px in rows), 0 12px padding.
- **Focus:** outline removed in favour of a 1px inset Ink ring.
- **Search:** 48px tall, 18px text, search icon at left, the live result count sits inside the field at right.
- **Error:** status text in Danger Red.

### Navigation
- Two text links (Footage, Labels) in the top bar, 15px weight 550, Quiet Ink; hover Ink; the current view is Ink with a 2px Ink underline drawn as an inset shadow.

### The Label Panel (signature)
The open clip's label. An 8px Amber Glass band crosses the top; below it the player bleeds full width on black, then the title, meta line, and blocks headed by 15px bold titles on Ink rules: Contains (ingredient rows with share bars), Details (a spec list of 88px terms and values), People, Your labels (square ink-bordered chips with remove buttons and an add field), Moments and Transcript (seek rows with Amber times, English translation in 13px Quiet Ink, Amber Wash on hover). It is shown only while a clip is open and closes with its × button or Esc, returning focus to the clip's plate. The library's own summary lives in the sidebar, ending with one computed line saying how the labels were made (found by looking, read from the files, added by you). A sticky Amber Wash status strip with an Amber border reports changes and offers undo.

### Share Bar (signature)
A 6px track (#ECE9E4) holding a fill in the label's category hue (Amber Glass when it has none) scaled with `scaleX` to the label's real share of frames (or of files, on the library label), with the figure right-aligned in 14px weight 600 tabular numerals.

### Motion
GSAP 3.15.1 with the Flip plugin, vendored. CSS state transitions use the shared `--ease` curve.
- **Panel entry:** the panel's content fades in from 16px right (opacity 0 to 1, x 16 to 0), 0.32s, `power3.out`.
- **Bar fill:** after a 0.12s delay, each share bar fills from `scaleX(0)` to its value, 0.6s, `power3.out`, staggered 0.05s strongest first, so the label prints.
- **Result changes:** Flip animates surviving plates to their new grid positions, 0.45s, `power3.out`; entering plates rise 12px and fade in, 0.35s, `power3.out`, staggered across 0.2s total. First render and replacing ghosts fade in over 0.2s.
- **Panel open and close:** the grid gives up or takes back a column; Flip slides the plates to their new places, 0.45s, `power3.inOut` (wide screens only).
- **Sidebar hide and show:** the sidebar column closes or opens over 0.35s on the shared `--ease`, its content sliding under the edge at a fixed width; the plates hold their size meanwhile, then Flip moves them into the new column count, 0.4s, `power3.inOut`. Under reduced motion it changes at once.
- **Day and night:** the switch's one moment. A View Transition reveals the new theme as a circle growing from the switch to the farthest corner, 0.52s on the shared `--ease`; under reduced motion, or without View Transitions, the theme changes at once.
- **Row flash:** a renamed or taught label's table row flashes from Amber Wash to transparent, 1.2s, `power2.out`.
- **CSS:** plate lift and image zoom (scale 1.03) at 0.25s / 0.35s on `cubic-bezier(.16, 1, .3, 1)`; colour and background hovers at 0.15s; button and chip press 0.1s; busy grid dims to 60% after 0.15s.
- **Reduced motion:** GSAP rests. The panel content only fades in over 0.15s; bars render at their value with no fill; Flip, the enter stagger and the row flash are skipped (results swap in with a 0.2s opacity fade); CSS keeps colour transitions only, removes the plate lift and image zoom, and stops the shimmer.

## Do's and Don'ts

### Do:
- **Do** draw structure with 1px Ink rules and keep every corner square; round only faces.
- **Do** reserve Amber Glass for the label band, share bars, matched-moment times and the open clip.
- **Do** set every size in Archivo with tabular figures, building hierarchy from weight (400 to 750) and size (12 to 28px).
- **Do** show quantities as a share bar plus a right-aligned figure, strongest first.
- **Do** make motion explain a data change (panel entry, bars printing their share, Flip on result changes) and let it rest fully under reduced motion.
- **Do** keep touch targets at the tap token (32px, 44px on coarse pointers).

### Don't:
- **Don't** let night mode become the dark media-library default (glowing thumbnails, a blue accent, gradients): it is the same printed label in neutral greys, with the same rules, hues and amber.
- **Don't** cast shadows on resting surfaces; the plate lift on hover is the only cast shadow.
- **Don't** add a second typeface, a second accent hue (Danger Red is for destruction and errors only), or uppercase tracked labels.
- **Don't** round buttons, chips, fields or plates.
- **Don't** crop thumbnails to fill; keep the clip's true orientation inside the 4:5 frame.
