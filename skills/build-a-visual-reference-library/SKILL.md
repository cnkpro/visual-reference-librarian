---
name: Build a Visual Reference Library
description: >-
  Use this when building or expanding a visual media reference library so it
  produces a deep, high-resolution, usable database in per-facet batches with
  brief gating, checkpoint budgets, machine hygiene, deterministic audit
  validation, and host syncing.
---
# Build a Visual Reference Library

Use this method to build or expand a deep, production-usable visual media reference database for interactive and traditional media design.

## 1. Confirm the 5-line brief before running (actual gate)
When given a topic, send a concise 5-line brief covering:
1. **Use case & medium:** Branding, motion, UI/UX, games, print, 3D modeling/sculpting, illustration, etc.
2. **Scope type, facets & target depth:**
   - **Broad domain / designscape** (era, genre, UI pattern, aesthetic): break into 4–6 facets; default to **100–300+ verified assets (~25–50 per facet)** built across per-facet batches.
   - **Single object / 3D subject / landmark:** break into coverage facets (full-body angles, sculptural/close-up details, surface/material/patina, archival/conservation, environment/scale); exhaust every distinct angle and archival scan (**30–60+ high-res views**, plus an explicit angle-coverage matrix showing any unphotographed sides).
   - Only do a 20–30 item sampler if the user explicitly asks for a quick pilot.
3. **Usability & resolution floor:** Minimum **1000 px long side** for photos, print spreads, posters, and video stills; **800 px** for vertical graphics/logos/icons. Rare irreplaceable archival exceptions must be flagged and kept under 10% of the library.
4. **Primary sources & media types:** Prioritize deep primary archives—Internet Archive full magazine/catalog scans and PDF page renders, museum IIIF/open-access high-res downloads, Flickr/editorial/design archives (Behance, Are.na, dedicated niche archives), Discogs/MusicBrainz high-res sleeves, and real video frame-grabs (`yt-dlp` + `ffmpeg`) for motion/camera/360° walkarounds—not just top search thumbnails or Wikipedia stubs.
5. **Destination & exclusions:** Host clean outputs under `~/reference-libraries/<topic-slug>/` on the user's preferred host machine (default: your preferred local or network host machine), and state any era, style, or AI-image exclusions upfront.

**Gate rule:** Pause for a quick user confirmation before launching a long collection run, unless the user explicitly said "just start" / "don't wait" or already provided all five answers.

## 2. Work in focused per-facet batches with a hard checkpoint budget
- Build **one facet or sub-niche per batch (25–40 verified high-res items per batch)** rather than trying to scrape 200 items in a single brittle run.
- **Phase budget (prevent runaway scouting):** Spend at most **8–10 minutes scouting/downloading per batch**, then **immediately run `libtool.py ingest`** on all verified candidates collected so far before doing any further searching. Never spend 20+ minutes exploring with zero files committed to `media/` and `index.csv`.
- Structure each library folder at `/workspace/reference-libraries/<topic-slug>/`:
  - `media/` — full-res verified files named `<id>_<short-title>.<ext>` (zero-padded 3-digit IDs, e.g. `001_...`)
  - `thumbs/` — clean thumbnails generated locally
  - `contact-sheets/` — per-facet contact sheets (`facet-<slug>.jpg`) plus `overview.jpg`
  - `index.csv` and `catalog.json` — canonical machine-readable database (appended per batch, never clobbered)
  - `LIBRARY.md` — scope, methodology, facet coverage (plus angle-coverage matrix for 3D/single-object subjects), item-by-item entries (source facts separated from design notes), gaps, and visual synthesis
  - `SEARCH_LOG.md` — exact queries, archive endpoints, timestamps, and dead ends
  - `rejected.md` — excluded candidates and exact reasons (below resolution floor, watermark, placeholder, duplicate, dead link)
- **Strict machine hygiene:** Keep all temporary scripts, raw video downloads, frame extractions, and helper binaries strictly inside `/workspace/reference-libraries/<topic-slug>/work/` on the bot's computer. **Never** write scratch folders, temp videos, or helper binaries to the user's personal machines, and always exclude `work/` when syncing to the host machine.

## 3. Enforce deterministic quality gates with `libtool.py`
Run `/workspace/reference-libraries/_tools/libtool.py` on every batch instead of writing one-off scripts:
- **Validate & filter:** Check image integrity, dimensions against resolution floor, and deduplicate by SHA-256 and perceptual hash (`dHash`).
- **Enrich:** Extract dominant hex color palettes, generate uniform thumbnails, and verify source page URLs (`HTTP 200`).
- **Merge & render:** Safely append validated batch items into `index.csv` and `catalog.json` (with `0644` permissions so local viewers/containers can read them) without overwriting prior batches, and generate per-facet contact sheets.

## 4. Document provenance and design value per item
Every item record must include:
- **Source facts:** ID, title, creator, date, facet/sub-niche, source page URL, direct media URL, retrieval date, dimensions, stated license (or `unknown`), how it was found (exact query/archive path), and confidence notes.
- **Design notes (kept separate from facts):** Why it was chosen, dominant hex palette, composition/grid, typography, lighting/texture, and motion/interaction qualities.

## 5. Present visually, audit deterministically, and sync cleanly
- Build or update **one living filterable reference-board Page** per library using local thumbnails (never external image URLs). For libraries over ~25 items, upload contact sheets and top hero stills via `WriteCanvasAsset` and embed compact local thumbnails for the full filterable grid so the Page stays fast and complete. Update the same Page as new batches land.
- Sync only the clean library folder (excluding `work/`) to the host machine (`~/reference-libraries/<topic-slug>/`) after each completed batch.
- **Audit before reporting:** Run `libtool.py audit <library-dir>` at the end of the run and pull all reported counts, resolution bands, duplicate stats, and exception IDs directly from that audit output—never from memory.
- Report back with exact verified counts per facet, pass/reject stats, standout finds, remaining gaps, and offer the next facet batch to deepen the database.
