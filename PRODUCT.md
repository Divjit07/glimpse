# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Claude, driven by the owner's director skill (main user).** The owner says "open Glimpse, find shots for this reel, make me a reel". Claude has to find shots by description, tag, person or spoken words, read exact file paths and times, and hand them to the edit. It works through a command line and Claude's built-in browser pane, so every control must be named, every view must have its own URL, and results must be readable as text.
- **The owner (a spa/beauty business).** Browses footage a few times a week to plan posts and ads, checks what Claude picked, fixes labels.
- **An editor / social media person.** Pulls many clips fast on busy days.
- A business partner may use it too, on their own Mac.

## Product Purpose

Glimpse is a private, local library for a business's raw photos and videos. It indexes a folder on the Mac and makes the footage findable: by describing the shot, by what was said, by who is in it, and by labels. The goal is to reuse raw footage to make content quickly. Success: a shot asked for in plain words is found in seconds, with its exact moment, by a person or by Claude.

## Positioning

Everything runs on the owner's Mac. Nothing is uploaded, there are no accounts, and client footage never leaves the machine. It understands the footage itself (what is shown, what is said, who appears), not only file names, and it is built to be driven by an AI director as much as by a person.

## Operating Context

- Media: phone footage from the spa (treatments, rooms, team, clients, offers), mostly vertical, some horizontal, some photos. Russian and English speech.
- Finished content goes everywhere: Reels and TikTok (vertical), paid ads (mixed), website and YouTube (horizontal). The vertical/horizontal split matters when picking shots.
- Runs at http://127.0.0.1:8765 from `uv run glimpse.py serve`, opened in Claude's browser pane or a normal browser. Indexing runs from `uv run glimpse.py index <folder>`.
- Claude's director skill and its footage-logger agent work with `shotlog.json` files (clips, segments with in/out seconds, kind, angle, scale, subject, sound moments).

## Capabilities and Constraints

- Search by description (MobileCLIP2-S2), spoken words (Whisper large-v3-turbo, with English translation by Opus-MT), file name, tag; filter by person (face grouping) and tag.
- Labels (tags): automatic ones (shot type, subject, format, sound, people count, year, offers) and the user's own. Required: add and remove on a file, rename everywhere, delete everywhere, merge two, and create new AI labels from a short description that Glimpse applies by itself.
- Single user per Mac, no login. It must never be exposed to the internet. Shared by giving the partner the code, not a link.
- Must work offline once models are downloaded.
- Terms: "file", "moment" (a time in a video), "label" (shown to people; "tag" in the code), "people".

## Brand Commitments

- Name: Glimpse.
- The owner asked for GSAP-driven motion.

## Evidence on Hand

- The owner's real test library: 5 spa clips and 1 photo (client footage; private, never shown outside this Mac, never committed).
- No logo, brand colours or fonts exist yet. No testimonials or figures; do not invent any.

## Product Principles

1. Find the moment, not just the file: always show where in a video the match is, and jump there.
2. Readable by a machine as well as a person: named controls, text results, linkable views, a command line.
3. Private by default: nothing leaves the Mac, no public links.
4. The footage leads: thumbnails and video are the main content; the interface stays out of their way.
5. Labels are the user's: anything automatic can be corrected and the correction survives re-indexing.

## Accessibility & Inclusion

- Fully usable by keyboard and by the accessibility tree (Claude reads pages that way): every control has a visible or accessible name, dialogs trap and return focus.
- Respect reduced motion: GSAP motion rests when the system asks for less motion.
