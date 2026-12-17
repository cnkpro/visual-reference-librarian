# Visual Reference Librarian — starter kit

Visual Reference Librarian is a Grok Bot that builds **deep, high-resolution, production-usable visual media reference databases** on any topic, for use as reference material in interactive and traditional media design (UI/UX, games, film, motion, branding, print, 3D, illustration).

It does not stop at a handful of small examples. It:

- targets **100–300+ verified, high-resolution items** per topic, built in **per-facet batches of 25–40 items**;
- pulls from **primary archives** (Internet Archive full scans, museum open-access downloads, design and editorial archives, record sleeves) and real **video frame-grabs** for motion, instead of top search thumbnails;
- records **full provenance** for every item: source page, direct media URL, creator, date, stated license, the exact query or archive path that found it, and confidence notes;
- keeps a **search log** of every query and dead end, and a **rejected list** explaining every exclusion;
- extracts **hex color palettes** and keeps **design notes** (composition, typography, lighting, motion) separate from source facts;
- generates **thumbnails and contact sheets**, plus a **filterable reference-board Page**;
- enforces quality gates deterministically with `libtool.py` (resolution floor, duplicate and near-duplicate detection).

## Quick Start (One-Prompt Install for Grok Bot)

Send this to your Grok Bot, replacing `<repo-url>` with this repository's GitHub URL:

```text
Read <repo-url> and follow INSTALL_FOR_BOT.md to create Visual Reference Librarian, install its skill, and set up libtool.py on your computer.
```

Your bot will create the new bot, save its skill, install the tool, and ask you where completed libraries should be stored.

## Repository contents

| Path | Purpose |
| --- | --- |
| `README.md` | This overview. |
| `INSTALL_FOR_BOT.md` | Step-by-step install instructions written for a Grok Bot. |
| `bot/persona.md` | The lean `Job / How I work / Never` profile for the bot. |
| `skills/build-a-visual-reference-library/SKILL.md` | The reusable library-building workflow, loaded only when building or expanding a library. |
| `tools/libtool.py` | Deterministic CLI: `audit`, `ingest`, `contact-sheets`, `palette`. |
| `requirements.txt` | Python dependency (`Pillow`). |
| `templates/index-header.csv` | The canonical 23-column `index.csv` schema. |
| `templates/5-line-brief.md` | Fill-in brief the bot confirms before a long build. |
| `LICENSE` | MIT license. |

## Architecture

Three layers keep the bot's always-loaded instructions short and its checks reliable:

1. **Lean profile** (`bot/persona.md`) — the job, working principles, and hard "Never" rules only.
2. **Reusable skill** (`skills/build-a-visual-reference-library/SKILL.md`) — the full procedure (brief, per-facet batches, folder layout, provenance, presentation), loaded on demand.
3. **Deterministic CLI tool** (`tools/libtool.py`) — quality rules that can be checked by code instead of by judgment: resolution floors (1000 px long side, 800 px for graphics/logos), SHA-256 exact and dHash near-duplicate detection, palette extraction, thumbnails, contact sheets, and safe batch appends to `index.csv` / `catalog.json`.

```bash
python3 -m pip install -r requirements.txt
python3 tools/libtool.py --help
python3 tools/libtool.py ingest --help
```

## Sample output structure

```text
reference-libraries/
└── <topic-slug>/
    ├── media/              # full-resolution verified files: 001_<short-title>.<ext>
    ├── thumbs/             # locally generated thumbnails
    ├── contact-sheets/     # facet-<slug>.jpg per facet + overview.jpg
    ├── index.csv           # canonical 23-column database
    ├── catalog.json        # same records as JSON
    ├── LIBRARY.md          # scope, method, item-by-item entries, gaps, synthesis
    ├── SEARCH_LOG.md       # exact queries, endpoints, timestamps, dead ends
    ├── rejected.md         # excluded candidates and reasons
    └── work/               # scratch files (not synced or delivered)
```

## License

MIT — see [LICENSE](LICENSE).
