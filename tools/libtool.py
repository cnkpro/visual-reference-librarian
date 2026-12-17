#!/usr/bin/env python3
"""libtool.py - library toolkit for the Visual Reference Librarian bot.

Standard library + Pillow only. Four subcommands:

  audit <library_dir>          read-only health check (files, resolution floor,
                               SHA-256 duplicates, dHash near-duplicates,
                               optional URL status checks)
  ingest <library_dir>         validate a batch of candidates, copy them into
                               media/, make thumbs, append to index.csv and
                               catalog.json, report rejects
  contact-sheets <library_dir> labelled overview (and per-facet) contact sheets
  palette <image_path>         top-N dominant colours of one image

Resolution floor (shared by audit and ingest)
--------------------------------------------
An image passes when
    max(width, height) >= --min-long-side                     (default 1000)
OR  the item is a *graphic* (flat design artefact such as a deck graphic,
    logo, wordmark, cover, ad, poster, catalog page, album sleeve) AND
    max(width, height) >= --min-graphic-side                  (default 800).
"Graphic" is decided by the candidate's / row's media_type or an optional
"kind" field containing "graphic", otherwise by keywords in facet/tags/title
(see GRAPHIC_KEYWORDS). Use --no-graphic-rule to judge every item by the
long-side rule alone. Audit always also reports the plain long-side count.

Canonical index.csv columns
---------------------------
id,title,creator,date,facet,sub_niche,source_page_url,direct_media_url,
local_file,thumb_file,dimensions,media_type,stated_license,retrieval_date,
search_query,source_site,why_chosen,palette_hex,design_notes,tags,
confidence_notes,sha256,dhash

sha256/dhash are optional: if an existing index.csv lacks them, ingest keeps
the existing header unchanged (hashes are then kept in catalog.json). A new
index.csv is created with all 23 columns.

Exit codes: 0 ok, 1 usage/IO error, 2 audit found problems (missing/corrupt
files or exact duplicates) - audit still never writes anything.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:  # pragma: no cover
    sys.stderr.write("Pillow is required: python3 -m pip install --user Pillow\n")
    sys.exit(1)

Image.MAX_IMAGE_PIXELS = None  # large archival scans are expected

VERSION = "1.0.0"

CANONICAL_COLUMNS = [
    "id", "title", "creator", "date", "facet", "sub_niche", "source_page_url",
    "direct_media_url", "local_file", "thumb_file", "dimensions", "media_type",
    "stated_license", "retrieval_date", "search_query", "source_site",
    "why_chosen", "palette_hex", "design_notes", "tags", "confidence_notes",
    "sha256", "dhash",
]

GRAPHIC_KEYWORDS = (
    "graphic", "deck", "logo", "wordmark", "branding", "type", "typography",
    "cover", "poster", "print", "editorial", "ad", "advert", "ads", "catalog",
    "catalogue", "album", "sleeve", "vhs", "magazine", "zine", "sticker",
    "illustration", "packaging", "label",
)
PHOTO_KEYWORDS = ("photo", "photograph", "still", "street", "architecture", "portrait")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff", ".bmp", ".avif"}
NEAR_DUP_DISTANCE = 6
THUMB_WIDTH = 480

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


# --------------------------------------------------------------------------- utils

def eprint(*a):
    print(*a, file=sys.stderr)


def slugify(text: str, maxlen: int = 60) -> str:
    text = (text or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (text[:maxlen].rstrip("-")) or "item"


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _flatten(im: Image.Image) -> Image.Image:
    """Return an RGB copy, compositing transparency on white; handles CMYK/L/P."""
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    return im.convert("RGB")


def open_image_checked(path: str):
    """Open and fully decode an image. Returns (image, None) or (None, reason)."""
    try:
        with Image.open(path) as probe:
            probe.verify()
        im = Image.open(path)
        im.load()
        return im, None
    except Exception as exc:  # noqa: BLE001 - any decode failure means corrupt
        return None, f"{type(exc).__name__}: {exc}"


def dhash64(im: Image.Image) -> str:
    """64-bit difference hash (9x8 greyscale, compare horizontal neighbours)."""
    g = _flatten(im).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def dominant_palette(im: Image.Image, n: int = 5) -> list[str]:
    """Top-n dominant colours as #rrggbb, most frequent first (median cut)."""
    rgb = _flatten(im)
    rgb.thumbnail((256, 256), Image.Resampling.LANCZOS)
    n = max(1, min(n, 256))
    q = rgb.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette() or []
    counts = sorted(q.getcolors() or [], reverse=True)
    out = []
    for _count, idx in counts[:n]:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        out.append(f"#{r:02x}{g:02x}{b:02x}")
    return out


def is_graphic(meta: dict) -> bool:
    kind = " ".join(str(meta.get(k, "") or "") for k in ("kind", "media_type")).lower()
    if "graphic" in kind:
        return True
    if "photo" in kind:
        return False
    text = " ".join(str(meta.get(k, "") or "") for k in ("facet", "sub_niche", "tags", "title")).lower()
    words = set(re.findall(r"[a-z]+", text))
    if words & set(PHOTO_KEYWORDS) and not (words & {"graphic", "deck", "logo"}):
        return False
    return bool(words & set(GRAPHIC_KEYWORDS))


def passes_floor(w: int, h: int, meta: dict, min_long: int, min_graphic: int,
                 graphic_rule: bool = True) -> tuple[bool, str]:
    long_side = max(w, h)
    if long_side >= min_long:
        return True, ""
    if graphic_rule and is_graphic(meta) and long_side >= min_graphic:
        return True, ""
    rule = f"long side {long_side} < {min_long}"
    if graphic_rule and is_graphic(meta):
        rule += f" (graphic floor {min_graphic})"
    return False, rule


def load_font(size: int, bold: bool = False):
    for p in (FONT_BOLD_CANDIDATES if bold else FONT_CANDIDATES):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:  # noqa: BLE001
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # older Pillow
        return ImageFont.load_default()


def read_index(library_dir: str) -> tuple[list[str], list[dict]]:
    path = os.path.join(library_dir, "index.csv")
    if not os.path.exists(path):
        return [], []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    return fields, rows


OUTPUT_MODE = 0o644  # world-readable so self-hosted viewers/containers can read outputs


def make_readable(path: str) -> None:
    """Force an output file to 0644 (mkstemp creates 0600; copy2 keeps source modes)."""
    try:
        os.chmod(path, OUTPUT_MODE)
    except OSError as exc:
        eprint(f"warning: could not chmod 0644 {path}: {exc}")


def ensure_dir(path: str) -> None:
    """Create missing directories (and their new parents) as 0755 so viewers can traverse them."""
    missing = []
    d = os.path.abspath(path)
    while d and not os.path.isdir(d):
        missing.append(d)
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    os.makedirs(path, exist_ok=True)
    for m in missing:
        try:
            os.chmod(m, 0o755)
        except OSError as exc:
            eprint(f"warning: could not chmod 0755 {m}: {exc}")


def atomic_write(path: str, write_fn) -> None:
    """Write via a temp file in the same directory, then os.replace, then chmod 0644."""
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".libtool-", dir=d)
    os.close(fd)
    try:
        write_fn(tmp)
        os.chmod(tmp, OUTPUT_MODE)
        os.replace(tmp, path)
        make_readable(path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def resolve_local(library_dir: str, local_file: str) -> str:
    if not local_file:
        return ""
    if os.path.isabs(local_file):
        return local_file
    return os.path.join(library_dir, local_file)


def list_media_files(library_dir: str) -> list[str]:
    media = os.path.join(library_dir, "media")
    if not os.path.isdir(media):
        return []
    return sorted(
        os.path.join("media", f) for f in os.listdir(media)
        if os.path.isfile(os.path.join(media, f)) and not f.startswith(".")
    )

# --------------------------------------------------------------------------- audit

def check_url(url: str, timeout: float = 15.0) -> str:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; libtool-audit/1.0)"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return str(resp.status)
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (400, 403, 405, 406, 429, 500, 501, 503):
                continue  # some hosts reject HEAD; retry with GET
            return str(exc.code)
        except Exception as exc:  # noqa: BLE001
            if method == "HEAD":
                continue
            return f"ERR {type(exc).__name__}"
    return "ERR"


def cmd_audit(args) -> int:
    lib = args.library_dir
    if not os.path.isdir(lib):
        eprint(f"error: not a directory: {lib}")
        return 1
    fields, rows = read_index(lib)
    media_files = list_media_files(lib)
    report: dict = {
        "library": os.path.abspath(lib),
        "index_columns": fields,
        "index_rows": len(rows),
        "media_files": len(media_files),
        "floor": {"min_long_side": args.min_long_side, "min_graphic_side": args.min_graphic_side,
                  "graphic_rule": not args.no_graphic_rule},
    }

    indexed = {os.path.normpath(r.get("local_file", "")) for r in rows if r.get("local_file")}
    report["media_not_in_index"] = [m for m in media_files if os.path.normpath(m) not in indexed]
    thumbs_dir = os.path.join(lib, "thumbs")
    report["missing_thumbs"] = [r.get("thumb_file") for r in rows
                                if r.get("thumb_file") and not os.path.exists(os.path.join(lib, r["thumb_file"]))]
    report["thumbs_count"] = len(os.listdir(thumbs_dir)) if os.path.isdir(thumbs_dir) else 0

    items = []
    for r in rows:
        items.append({"id": r.get("id", ""), "file": r.get("local_file", ""), "meta": r})
    for m in report["media_not_in_index"]:
        items.append({"id": "(unindexed)", "file": m, "meta": {}})

    missing, corrupt, dims_mismatch = [], [], []
    infos = []
    buckets = Counter()
    for it in items:
        p = resolve_local(lib, it["file"])
        if not it["file"] or not os.path.isfile(p):
            missing.append({"id": it["id"], "file": it["file"]})
            continue
        im, err = open_image_checked(p)
        if err:
            corrupt.append({"id": it["id"], "file": it["file"], "error": err})
            continue
        w, h = im.size
        declared = (it["meta"].get("dimensions") or "").lower().replace(" ", "").replace("\u00d7", "x")
        if declared and declared != f"{w}x{h}":
            dims_mismatch.append({"id": it["id"], "file": it["file"], "index": declared, "actual": f"{w}x{h}"})
        ls = max(w, h)
        bucket = ("<500" if ls < 500 else "500-799" if ls < 800 else "800-999" if ls < 1000
                  else "1000-1499" if ls < 1500 else "1500-2499" if ls < 2500 else ">=2500")
        buckets[bucket] += 1
        infos.append({
            "id": it["id"], "file": it["file"], "w": w, "h": h, "long": ls, "short": min(w, h),
            "graphic": is_graphic(it["meta"]), "sha256": sha256_file(p), "dhash": dhash64(im),
        })
        im.close()

    below_long = [i for i in infos if i["long"] < args.min_long_side]
    below_floor = []
    for i in infos:
        ok, why = passes_floor(i["w"], i["h"], {"kind": "graphic" if i["graphic"] else "photo"},
                               args.min_long_side, args.min_graphic_side, not args.no_graphic_rule)
        if not ok:
            below_floor.append((i, why))

    by_sha = defaultdict(list)
    for i in infos:
        by_sha[i["sha256"]].append(i)
    exact = [v for v in by_sha.values() if len(v) > 1]

    near = []
    for a in range(len(infos)):
        for b in range(a + 1, len(infos)):
            if infos[a]["sha256"] == infos[b]["sha256"]:
                continue
            d = hamming(infos[a]["dhash"], infos[b]["dhash"])
            if d <= args.near_dup_distance:
                near.append((infos[a], infos[b], d))

    ids = [r.get("id", "") for r in rows]
    dup_ids = [k for k, v in Counter(ids).items() if v > 1]

    report.update({
        "inspected_images": len(infos),
        "missing": missing,
        "corrupt": corrupt,
        "dimensions_mismatch": dims_mismatch,
        "duplicate_ids": dup_ids,
        "long_side_buckets": {k: buckets.get(k, 0) for k in ("<500", "500-799", "800-999", "1000-1499", "1500-2499", ">=2500")},
        "below_long_side": [{"id": i["id"], "file": i["file"], "dimensions": f'{i["w"]}x{i["h"]}',
                             "graphic": i["graphic"]} for i in below_long],
        "below_floor": [{"id": i["id"], "file": i["file"], "dimensions": f'{i["w"]}x{i["h"]}',
                         "reason": why} for i, why in below_floor],
        "exact_duplicates": [[{"id": i["id"], "file": i["file"], "sha256": i["sha256"]} for i in g] for g in exact],
        "near_duplicates": [{"a": {"id": a["id"], "file": a["file"]}, "b": {"id": b["id"], "file": b["file"]},
                             "distance": d} for a, b, d in near],
        "near_dup_distance": args.near_dup_distance,
    })

    if args.check_urls:
        urls = sorted({(r.get("source_page_url") or "").strip() for r in rows} - {""})
        with ThreadPoolExecutor(max_workers=8) as ex:
            statuses = dict(zip(urls, ex.map(check_url, urls)))
        report["url_status"] = statuses
        report["urls_not_ok"] = {u: s for u, s in statuses.items() if not s.startswith("2")}
        report["rows_without_source_page_url"] = [r.get("id") for r in rows if not (r.get("source_page_url") or "").strip()]

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        p = print
        p(f"AUDIT (read-only): {report['library']}")
        p(f"  index.csv rows: {len(rows)}   media/ files: {len(media_files)}   thumbs/ files: {report['thumbs_count']}")
        p(f"  index columns ({len(fields)}): {', '.join(fields)}")
        p(f"  images inspected OK: {len(infos)}")
        p(f"  missing files: {len(missing)}")
        for m in missing:
            p(f"      - {m['id']} {m['file']}")
        p(f"  corrupt/undecodable: {len(corrupt)}")
        for m in corrupt:
            p(f"      - {m['id']} {m['file']}: {m['error']}")
        p(f"  media files not listed in index: {len(report['media_not_in_index'])}")
        for m in report["media_not_in_index"]:
            p(f"      - {m}")
        p(f"  missing thumbnails: {len(report['missing_thumbs'])}")
        for m in report["missing_thumbs"]:
            p(f"      - {m}")
        p(f"  index dimensions != actual: {len(dims_mismatch)}")
        for m in dims_mismatch:
            p(f"      - {m['id']} {m['file']}: index {m['index']} actual {m['actual']}")
        if dup_ids:
            p(f"  duplicate ids in index: {', '.join(dup_ids)}")
        p("  long-side distribution: " + ", ".join(f"{k}: {v}" for k, v in report["long_side_buckets"].items()))
        p(f"  long side < {args.min_long_side}px: {len(below_long)}")
        for i in below_long:
            p(f"      - {i['id']} {os.path.basename(i['file'])} {i['w']}x{i['h']}" + ("  [graphic]" if i["graphic"] else ""))
        rule = (f"long side >= {args.min_long_side}, or graphic with long side >= {args.min_graphic_side}"
                if not args.no_graphic_rule else f"long side >= {args.min_long_side}")
        p(f"  below resolution floor ({rule}): {len(below_floor)}")
        for i, why in below_floor:
            p(f"      - {i['id']} {os.path.basename(i['file'])} {i['w']}x{i['h']}  ({why})")
        p(f"  exact SHA-256 duplicate groups: {len(exact)}")
        for g in exact:
            p("      - " + " == ".join(f"{i['id']} {os.path.basename(i['file'])}" for i in g))
        p(f"  near-duplicate pairs (dHash distance <= {args.near_dup_distance}): {len(near)}")
        for a, b, d in near:
            p(f"      - {a['id']} {os.path.basename(a['file'])}  ~  {b['id']} {os.path.basename(b['file'])}  (d={d})")
        if args.check_urls:
            st = report["url_status"]
            p(f"  source_page_url checked: {len(st)} unique; not OK: {len(report['urls_not_ok'])}")
            for u, s in sorted(st.items()):
                p(f"      - [{s}] {u}")
            if report["rows_without_source_page_url"]:
                p(f"  rows without source_page_url: {', '.join(report['rows_without_source_page_url'])}")
    problems = bool(missing or corrupt or exact or dup_ids)
    return 2 if problems else 0


# --------------------------------------------------------------------------- ingest

def load_batch(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        for key in ("items", "candidates", "batch"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError("batch JSON must be an array of candidate objects")
    return data


def candidate_path(c: dict, batch_dir: str, lib: str) -> str:
    for key in ("file", "path", "local_path", "source_file", "local_file"):
        v = c.get(key)
        if v:
            if os.path.isabs(v):
                return v
            for base in (batch_dir, os.getcwd(), lib):
                cand = os.path.join(base, v)
                if os.path.exists(cand):
                    return cand
            return os.path.join(batch_dir, v)
    return ""


def _max_numeric_id(values) -> int:
    mx = 0
    for v in values:
        m = re.match(r"\d+", str(v or "").strip())
        if m:
            mx = max(mx, int(m.group()))
    return mx


def cmd_ingest(args) -> int:
    lib = args.library_dir
    ensure_dir(lib)
    try:
        batch = load_batch(args.batch_json)
    except Exception as exc:  # noqa: BLE001
        eprint(f"error: cannot read batch JSON: {exc}")
        return 1
    batch_dir = os.path.dirname(os.path.abspath(args.batch_json))

    fields, rows = read_index(lib)
    index_path = os.path.join(lib, "index.csv")
    index_existed = os.path.exists(index_path)
    if not fields:
        fields = list(CANONICAL_COLUMNS)
    media_files = list_media_files(lib)
    catalog, catalog_path = read_catalog(lib)

    cat_items = []
    if isinstance(catalog, list):
        cat_items = catalog
    elif isinstance(catalog, dict) and isinstance(catalog.get("items"), list):
        cat_items = catalog["items"]
    cat_by_id = {str(c.get("id")): c for c in cat_items if isinstance(c, dict)}

    # Existing hashes: index columns when present, else catalog.json, else computed from media/.
    existing = []
    seen_files = set()
    for r in rows:
        lf = r.get("local_file", "")
        p = resolve_local(lib, lf)
        ci = cat_by_id.get(str(r.get("id")), {})
        sha = (r.get("sha256") or "").strip() or str(ci.get("sha256", "") or "")
        dh = (r.get("dhash") or "").strip() or str(ci.get("dhash", "") or "")
        if os.path.isfile(p):
            seen_files.add(os.path.normpath(lf))
            if not sha:
                sha = sha256_file(p)
            if not dh:
                im, err = open_image_checked(p)
                dh = dhash64(im) if not err else ""
                if im is not None:
                    im.close()
        existing.append({"id": r.get("id", ""), "file": lf, "sha256": sha, "dhash": dh})
    for m in media_files:  # media on disk but not indexed still counts for dedupe
        if os.path.normpath(m) in seen_files:
            continue
        p = os.path.join(lib, m)
        im, err = open_image_checked(p)
        existing.append({"id": "(unindexed)", "file": m, "sha256": sha256_file(p),
                         "dhash": dhash64(im) if not err else ""})
        if im is not None:
            im.close()

    media_prefixes = []
    for f in media_files:
        m = re.match(r"(\d+)[_-]", os.path.basename(f))
        if m:
            media_prefixes.append(m.group(1))
    nid = _max_numeric_id([r.get("id") for r in rows] + media_prefixes +
                          [c.get("id") for c in cat_items if isinstance(c, dict)]) + 1

    today = _dt.date.today().isoformat()
    accepted, rejected = [], []
    media_dir = os.path.join(lib, "media")
    thumbs_dir = os.path.join(lib, "thumbs")

    for idx, c in enumerate(batch):
        if not isinstance(c, dict):
            rejected.append({"batch_index": idx, "candidate": c, "reason": "candidate is not an object"})
            continue
        label = c.get("title") or c.get("file") or c.get("local_file") or f"#{idx}"
        src = candidate_path(c, batch_dir, lib)
        if not src or not os.path.isfile(src):
            rejected.append({"batch_index": idx, "title": label, "file": src, "reason": "file not found"})
            continue
        im, err = open_image_checked(src)
        if err:
            rejected.append({"batch_index": idx, "title": label, "file": src,
                             "reason": f"corrupt or not an image ({err})"})
            continue
        w, h = im.size
        sha = sha256_file(src)
        dh = dhash64(im)

        dup = next((e for e in existing if e["sha256"] and e["sha256"] == sha), None)
        if dup:
            rejected.append({"batch_index": idx, "title": label, "file": src,
                             "reason": f"exact duplicate (SHA-256) of {dup['id']} {dup['file']}"})
            im.close()
            continue
        near = None
        for e in existing:
            if e["dhash"]:
                d = hamming(e["dhash"], dh)
                if d <= args.near_dup_distance:
                    near = (e, d)
                    break
        if near and not args.allow_near_duplicates:
            e, d = near
            rejected.append({"batch_index": idx, "title": label, "file": src,
                             "reason": f"near-duplicate of {e['id']} {e['file']} (dHash distance {d} <= {args.near_dup_distance})"})
            im.close()
            continue

        ok, why = passes_floor(w, h, c, args.min_long_side, args.min_graphic_side, not args.no_graphic_rule)
        below = not ok
        if below and not args.allow_below_floor:
            rejected.append({"batch_index": idx, "title": label, "file": src,
                             "dimensions": f"{w}x{h}", "reason": f"below resolution floor: {why}"})
            im.close()
            continue

        new_id = f"{nid:03d}"
        nid += 1
        ext = os.path.splitext(src)[1].lower()
        fmt = (im.format or "").lower()
        if ext not in IMAGE_EXTS:
            ext = {"jpeg": ".jpg", "png": ".png", "gif": ".gif", "webp": ".webp", "tiff": ".tif"}.get(fmt, ".jpg")
        base_slug = slugify(c.get("slug") or c.get("title") or os.path.splitext(os.path.basename(src))[0])
        stem = f"{new_id}_{base_slug}"
        dest_rel = "media/" + stem + ext
        thumb_rel = "thumbs/" + stem + ".jpg"

        ensure_dir(media_dir)
        ensure_dir(thumbs_dir)
        shutil.copy2(src, os.path.join(lib, dest_rel))  # byte-identical copy keeps sha256 valid
        make_readable(os.path.join(lib, dest_rel))
        rgb = _flatten(im)
        tw = THUMB_WIDTH
        th = max(1, round(rgb.height * tw / rgb.width))
        rgb.resize((tw, th), Image.Resampling.LANCZOS).save(
            os.path.join(lib, thumb_rel), "JPEG", quality=85, optimize=True)
        make_readable(os.path.join(lib, thumb_rel))

        supplied_pal = str(c.get("palette_hex") or "").strip()
        palette = supplied_pal or " ".join(dominant_palette(im, 5))
        im.close()

        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif",
                "webp": "image/webp", "tif": "image/tiff", "tiff": "image/tiff",
                "bmp": "image/bmp"}.get(ext.lstrip("."), "")
        row = {k: "" for k in fields}
        for k in fields:
            if k in c and c[k] is not None and k not in ("id", "local_file", "thumb_file", "dimensions"):
                v = c[k]
                row[k] = " ".join(map(str, v)) if isinstance(v, list) else str(v)
        row.update({"id": new_id, "local_file": dest_rel, "thumb_file": thumb_rel, "dimensions": f"{w}x{h}"})
        if not row.get("media_type"):
            row["media_type"] = mime
        if not row.get("retrieval_date"):
            row["retrieval_date"] = today
        row["palette_hex"] = palette
        notes = []
        if below:
            notes.append(f"below resolution floor ({why}); admitted via --allow-below-floor")
        if near:
            notes.append(f"near-duplicate of {near[0]['id']} (d={near[1]}); admitted via --allow-near-duplicates")
        if notes:
            row["confidence_notes"] = ((row.get("confidence_notes") or "") + " | " if row.get("confidence_notes") else "") + "; ".join(notes)
        if "sha256" in fields:
            row["sha256"] = sha
        if "dhash" in fields:
            row["dhash"] = dh
        rows.append(row)
        existing.append({"id": new_id, "file": dest_rel, "sha256": sha, "dhash": dh})
        accepted.append({"id": new_id, "title": row.get("title", ""), "source": src,
                         "local_file": dest_rel, "thumb_file": thumb_rel,
                         "dimensions": row["dimensions"], "sha256": sha, "dhash": dh,
                         "palette_hex": palette, "below_floor": below})

    # index.csv: atomic rewrite that keeps every existing row and the existing header.
    if accepted or not index_existed:
        def _w(tmp):
            with open(tmp, "w", newline="", encoding="utf-8") as fh:
                wtr = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
                wtr.writeheader()
                for r in rows:
                    wtr.writerow({k: (r.get(k) if r.get(k) is not None else "") for k in fields})
        atomic_write(index_path, _w)

    # catalog.json: mirror of all index rows plus sha256/dhash. Unknown top-level keys and
    # extra keys already present on catalog items are preserved.
    if accepted or catalog is None:
        ex_by_id = {e["id"]: e for e in existing}
        new_items = []
        for r in rows:
            item = dict(cat_by_id.get(str(r.get("id")), {}))
            item.update({k: r.get(k, "") for k in fields})
            e = ex_by_id.get(r.get("id")) or {}
            item["sha256"] = r.get("sha256") or e.get("sha256", "") or item.get("sha256", "")
            item["dhash"] = r.get("dhash") or e.get("dhash", "") or item.get("dhash", "")
            new_items.append(item)
        if isinstance(catalog, list):
            out = new_items
        else:
            out = dict(catalog) if isinstance(catalog, dict) else {}
            out["items"] = new_items
            out["updated"] = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
            out["count"] = len(new_items)

        def _wc(tmp):
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(out, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
        atomic_write(catalog_path, _wc)

    rep_dir = args.report_dir or os.path.join(lib, "ingest-reports")
    ensure_dir(rep_dir)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    batch_name = slugify(os.path.splitext(os.path.basename(args.batch_json))[0])
    rep_json = os.path.join(rep_dir, f"ingest-{stamp}-{batch_name}.json")
    rep_md = os.path.join(rep_dir, f"ingest-{stamp}-{batch_name}.md")
    summary = {
        "library": os.path.abspath(lib), "batch_json": os.path.abspath(args.batch_json),
        "run_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "floor": {"min_long_side": args.min_long_side, "min_graphic_side": args.min_graphic_side,
                  "graphic_rule": not args.no_graphic_rule, "allow_below_floor": args.allow_below_floor},
        "candidates": len(batch), "accepted": accepted, "rejected": rejected,
        "index_rows_after": len(rows),
    }
    with open(rep_json, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    with open(rep_md, "w", encoding="utf-8") as fh:
        fh.write(f"# Ingest report - {os.path.basename(os.path.abspath(lib))} - {summary['run_at']}\n\n")
        fh.write(f"Batch: {summary['batch_json']}  \n")
        fh.write(f"Candidates: {len(batch)} | accepted: {len(accepted)} | rejected: {len(rejected)}\n\n")
        fh.write("## Accepted\n\n| ID | Title | Dimensions | File |\n|---|---|---|---|\n")
        for a in accepted:
            fh.write(f"| {a['id']} | {str(a['title']).replace('|', '/')} | {a['dimensions']} | {a['local_file']} |\n")
        fh.write("\n## Rejected\n\n| Batch # | Candidate | Reason |\n|---|---|---|\n")
        for r in rejected:
            fh.write(f"| {r.get('batch_index')} | {str(r.get('title', r.get('candidate', ''))).replace('|', '/')} | {str(r['reason']).replace('|', '/')} |\n")
    make_readable(rep_json)
    make_readable(rep_md)

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"INGEST: {len(batch)} candidates -> accepted {len(accepted)}, rejected {len(rejected)}")
        for a in accepted:
            print(f"  + {a['id']} {a['local_file']} {a['dimensions']}" + ("  [below floor, allowed]" if a["below_floor"] else ""))
        for r in rejected:
            print(f"  - #{r.get('batch_index')} {r.get('title', '')}: {r['reason']}")
        print(f"  index rows now: {len(rows)}")
        print(f"  report: {rep_json}")
        print(f"  report: {rep_md}")
    return 0


def read_catalog(lib: str):
    path = os.path.join(lib, "catalog.json")
    if not os.path.exists(path):
        return None, path
    with open(path, encoding="utf-8") as fh:
        return json.load(fh), path


# --------------------------------------------------------------------------- contact sheets

def _fit(im: Image.Image, box_w: int, box_h: int) -> Image.Image:
    rgb = _flatten(im)
    rgb.thumbnail((box_w, box_h), Image.Resampling.LANCZOS)
    return rgb


def _ellipsize(draw, text, font, max_w):
    text = text or ""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "\u2026", font=font) > max_w:
        text = text[:-1]
    return text.rstrip() + "\u2026"


def _wrap(draw, text, font, max_w, max_lines=2):
    words = (text or "").split()
    lines, cur, i = [], "", 0
    while i < len(words):
        t = (cur + " " + words[i]).strip()
        if draw.textlength(t, font=font) <= max_w or not cur:
            cur = t
            i += 1
        else:
            lines.append(cur)
            cur = ""
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
        i = len(words)
    if lines and i < len(words):
        lines[-1] = _ellipsize(draw, lines[-1] + " " + " ".join(words[i:]), font, max_w)
    return [_ellipsize(draw, ln, font, max_w) for ln in lines]


def build_sheet(lib: str, entries: list[dict], out_path: str, cols: int, thumb_w: int, heading: str) -> None:
    cols = max(1, min(cols, max(1, len(entries))))
    pad = max(8, thumb_w // 16)
    cell_img_h = int(thumb_w * 1.25)
    f_head = load_font(max(16, thumb_w // 12), bold=True)
    f_id = load_font(max(12, thumb_w // 18), bold=True)
    f_txt = load_font(max(11, thumb_w // 22))
    line_h = int(getattr(f_txt, "size", 12) * 1.35)
    id_h = int(getattr(f_id, "size", 14) * 1.4)
    cap_h = id_h + 3 * line_h + pad // 2
    head_h = int(getattr(f_head, "size", 18) * 2)
    rows_n = max(1, (len(entries) + cols - 1) // cols)
    W = pad + cols * (thumb_w + pad)
    H = head_h + rows_n * (cell_img_h + cap_h + pad) + pad
    sheet = Image.new("RGB", (W, H), (245, 245, 243))
    d = ImageDraw.Draw(sheet)
    d.text((pad, head_h // 3), heading, fill=(20, 20, 20), font=f_head)
    for n, e in enumerate(entries):
        r, c = divmod(n, cols)
        x = pad + c * (thumb_w + pad)
        y = head_h + r * (cell_img_h + cap_h + pad)
        d.rectangle([x, y, x + thumb_w - 1, y + cell_img_h - 1], fill=(228, 228, 226))
        src = resolve_local(lib, e.get("thumb_file") or "")
        if not os.path.isfile(src):
            src = resolve_local(lib, e.get("local_file") or "")
        im = None
        if os.path.isfile(src):
            im, _err = open_image_checked(src)
        if im is not None:
            t = _fit(im, thumb_w, cell_img_h)
            sheet.paste(t, (x + (thumb_w - t.width) // 2, y + (cell_img_h - t.height) // 2))
            im.close()
        else:
            d.text((x + 6, y + 6), "missing", fill=(180, 0, 0), font=f_txt)
        cy = y + cell_img_h + pad // 3
        d.text((x, cy), f"#{e.get('id', '')}   {e.get('dimensions', '')}", fill=(20, 20, 20), font=f_id)
        cy += id_h
        for ln in _wrap(d, e.get("title", ""), f_txt, thumb_w, 2):
            d.text((x, cy), ln, fill=(30, 30, 30), font=f_txt)
            cy += line_h
        # facet on its own line under the title block (fixed position keeps rows aligned)
        fy = y + cell_img_h + pad // 3 + id_h + 2 * line_h
        d.text((x, fy), _ellipsize(d, e.get("facet", ""), f_txt, thumb_w), fill=(105, 105, 105), font=f_txt)
    ensure_dir(os.path.dirname(out_path))
    sheet.save(out_path, "JPEG", quality=88, optimize=True)
    make_readable(out_path)


def cmd_contact_sheets(args) -> int:
    lib = args.library_dir
    if not os.path.isdir(lib):
        eprint(f"error: not a directory: {lib}")
        return 1
    _fields, rows = read_index(lib)
    if not rows:
        eprint("error: index.csv missing or empty")
        return 1
    out_dir = os.path.join(lib, "contact-sheets")
    name = os.path.basename(os.path.abspath(lib))
    made = []
    ov = os.path.join(out_dir, "overview.jpg")
    build_sheet(lib, rows, ov, args.cols, args.thumb_width, f"{name} - overview ({len(rows)} items)")
    made.append(ov)
    if args.per_facet:
        groups = defaultdict(list)
        for r in rows:
            groups[(r.get("facet") or "Unfaceted").strip()].append(r)
        for facet, items in groups.items():
            p = os.path.join(out_dir, f"facet-{slugify(facet)}.jpg")
            build_sheet(lib, items, p, args.cols, args.thumb_width, f"{name} - {facet} ({len(items)} items)")
            made.append(p)
    for m in made:
        with Image.open(m) as im:
            print(f"  wrote {m} ({im.width}x{im.height})")
    return 0


# --------------------------------------------------------------------------- palette

def cmd_palette(args) -> int:
    im, err = open_image_checked(args.image_path)
    if err:
        eprint(f"error: cannot read image {args.image_path}: {err}")
        return 1
    cols = dominant_palette(im, args.colors)
    if args.json:
        print(json.dumps({"image": args.image_path, "colors": cols}))
    else:
        print(" ".join(cols))
    return 0


# --------------------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="libtool.py",
        description="Library toolkit for Visual Reference Librarian: audit, ingest, contact sheets, palette.",
        epilog=("Resolution floor: long side >= --min-long-side (1000), OR a graphic item\n"
                "(deck, logo, cover, ad, poster, catalog, sleeve...) with long side >= --min-graphic-side (800).\n"
                "'audit' never writes files. Run '<command> --help' for details."),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = ap.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    a = sub.add_parser("audit", help="read-only health check of a library directory",
                       description="Read-only audit of media/, thumbs/ and index.csv. Never modifies any file. "
                                   "Exit code 2 if files are missing/corrupt or exact duplicates exist.")
    a.add_argument("library_dir")
    a.add_argument("--min-long-side", type=int, default=1000, help="resolution floor on the long side (default 1000)")
    a.add_argument("--min-graphic-side", type=int, default=800, help="relaxed long-side floor for graphic items (default 800)")
    a.add_argument("--no-graphic-rule", action="store_true", help="judge every item by --min-long-side only")
    a.add_argument("--near-dup-distance", type=int, default=NEAR_DUP_DISTANCE,
                   help="max dHash Hamming distance for near-duplicates (default 6)")
    a.add_argument("--check-urls", action="store_true", help="HTTP-check every source_page_url")
    a.add_argument("--json", action="store_true", help="print the report as JSON (stdout only)")
    a.set_defaults(func=cmd_audit)

    i = sub.add_parser("ingest", help="validate and add a batch of candidates",
                       description="Validate candidates from a JSON array (file path + index.csv metadata fields), "
                                   "copy accepted files into media/, write 480px-wide thumbs, append to index.csv "
                                   "and catalog.json, and write reports to <library_dir>/ingest-reports/.")
    i.add_argument("library_dir")
    i.add_argument("--batch-json", required=True,
                   help="JSON array of candidates; each needs a file path ('file', 'path', 'local_path', "
                        "'source_file' or 'local_file') plus metadata fields matching index.csv")
    i.add_argument("--min-long-side", type=int, default=1000, help="resolution floor on the long side (default 1000)")
    i.add_argument("--min-graphic-side", type=int, default=800, help="relaxed long-side floor for graphic items (default 800)")
    i.add_argument("--no-graphic-rule", action="store_true", help="judge every item by --min-long-side only")
    i.add_argument("--allow-below-floor", action="store_true",
                   help="accept below-floor images but flag them in confidence_notes")
    i.add_argument("--near-dup-distance", type=int, default=NEAR_DUP_DISTANCE)
    i.add_argument("--allow-near-duplicates", action="store_true", help="accept near-duplicates but flag them")
    i.add_argument("--report-dir", help="where to write reports (default <library_dir>/ingest-reports)")
    i.add_argument("--json", action="store_true", help="print the report as JSON")
    i.set_defaults(func=cmd_ingest)

    c = sub.add_parser("contact-sheets", help="build labelled contact sheets in <library_dir>/contact-sheets/")
    c.add_argument("library_dir")
    c.add_argument("--per-facet", action="store_true", help="also write facet-<slug>.jpg for each facet")
    c.add_argument("--cols", type=int, default=6, help="columns per sheet (default 6)")
    c.add_argument("--thumb-width", type=int, default=320, help="cell width in px (default 320)")
    c.set_defaults(func=cmd_contact_sheets)

    p = sub.add_parser("palette", help="print top-N dominant hex colours of one image")
    p.add_argument("image_path")
    p.add_argument("--colors", type=int, default=5, help="number of colours (default 5)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_palette)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
