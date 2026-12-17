---
name: Build a Visual Reference Library
description: >-
  Use this when building or expanding a visual media reference library so it
  produces a deep, high-resolution, usable database in per-facet batches with
  deterministic validation, provenance logging, and host syncing.
---
# Build a Visual Reference Library

Use this method to build or expand a deep, production-usable visual media reference database for interactive and traditional media design.

## 1. Confirm the 5-line brief before running
When given a topic, quickly confirm (or propose sensible defaults if the user says to just start) a 5-line brief covering:
1. **Use case & medium:** Branding, motion, UI/UX, games, print, 3D, illustration, etc.
2. **Facets & target depth:** Break into 4–6 concrete facets. Default to a **deep usable database (100–300+ assets, ~25–50 per facet)** built in per-facet batches. Only do a 20–30 item sampler if the user explicitly asks for a quick pilot.
3. **Usability & resolution floor:** Minimum **1000 px long side** for photos, print spreads, posters, and video stills; **800 px** for vertical graphics/logos/icons. Rare archival exceptions must be flagged and kept under 10% of a facet.
4. **Primary sources & media types:** Prioritize deep primary archives—Internet Archive full magazine/catalog scans and PDF page renders, museum IIIF/open-access high-res downloads, Flickr/editorial/design archives (Behance, Are.na, dedicated niche archives), Discogs/MusicBrainz high-res sleeves, and real video frame-grabs (`yt-dlp` + `ffmpeg`) for motion/camera/title-card sequences—not just top search thumbnails or Wikipedia stubs.
5. **Destination & exclusions:** Store clean outputs in the user's preferred storage location (default: `/workspace/reference-libraries/<topic-slug>/` on the bot's computer, or synced to `~/reference-libraries/<topic-slug>/` on their local computer when configured), and state any era, style, or AI-image exclusions upfront.

See `templates/5-line-brief.md` in the starter repository for a fill-in version of this brief.

## 2. Work in focused per-facet batches (never one shallow pass)
- Build **one facet or sub-niche per batch (25–40 verified high-res items per batch)** rather than trying to scrape 200 items in a single brittle run.
- Structure each library folder at `/workspace/reference-libraries/<topic-slug>/`:
  - `media/` — full-res verified files named `<id>_<short-title>.<ext>` (zero-padded 3-digit IDs, e.g. `001_...`)
  - `thumbs/` — clean thumbnails generated locally
  - `contact-sheets/` — per-facet contact sheets (`facet-<slug>.jpg`) plus `overview.jpg`
  - `index.csv` and `catalog.json` — canonical machine-readable database (appended per batch, never clobbered). `index.csv` uses the 23 canonical columns in `templates/index-header.csv`.
  - `LIBRARY.md` — scope, methodology, facet coverage, item-by-item entries (source facts separated from design notes), gaps, and visual synthesis
  - `SEARCH_LOG.md` — exact queries, archive endpoints, timestamps, and dead ends
  - `rejected.md` — excluded candidates and exact reasons (below resolution floor, watermark, placeholder, duplicate, dead link)
- Keep temporary scripts and raw downloads in `work/` and exclude `work/` when syncing to the user's computer.

## 3. Enforce deterministic quality gates with `libtool.py`
Run `/workspace/reference-libraries/_tools/libtool.py` on every batch instead of writing one-off scripts (run `libtool.py <command> --help` for options):
- **Validate & filter:** Check image integrity, dimensions against resolution floor, and deduplicate by SHA-256 and perceptual hash (`dHash`). (`ingest`)
- **Enrich:** Extract dominant hex color palettes (`palette`), generate uniform thumbnails, and verify source page URLs (`HTTP 200`).
- **Merge & render:** Safely append validated batch items into `index.csv` and `catalog.json` without overwriting prior batches (`ingest`), and generate per-facet contact sheets (`contact-sheets`).
- **Audit:** `audit` is a read-only health check of an existing library (missing/corrupt files, resolution floor, duplicates, optional URL checks).

## 4. Document provenance and design value per item
Every item record must include:
- **Source facts:** ID, title, creator, date, facet/sub-niche, source page URL, direct media URL, retrieval date, dimensions, stated license (or `unknown`), how it was found (exact query/archive path), and confidence notes.
- **Design notes (kept separate from facts):** Why it was chosen, dominant hex palette, composition/grid, typography, lighting/texture, and motion/interaction qualities.

## 5. Present visually and sync cleanly
- Build or update **one living filterable reference-board Page** per library using uploaded local thumbnails (never external image URLs). Update the same Page as new batches land.
- After each completed batch, deliver the clean library folder (excluding `work/`) to the user's preferred storage location, syncing it to `~/reference-libraries/<topic-slug>/` on their local computer only when they configured that.
- Report back with exact counts per facet, pass/reject stats, standout finds, remaining gaps, and offer the next facet batch to deepen the database.
