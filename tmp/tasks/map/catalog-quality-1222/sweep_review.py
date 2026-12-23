"""Build a local review page of the worst sweep maps, each beside a clean map of that ground.

Usage:
  python3 sweep_review.py maps OUT.jsonl
  python3 sweep_review.py build DETAIL.jsonl OUT_DIR [WORKERS]

The maps step writes the maps to measure again with SWEEP_DETAIL=1: each public map of
sweep-flags.jsonl with a severe flag, and the maps in EXTRA that the r3 sweep did not read. A
flag is severe when a block turns more than 5 degrees, its row RMS exceeds 3 degrees, or a hole
exceeds 100 m2.

The build step reads the detail results and flags them again against the block baselines of
sweep.jsonl. For each flagged block it finds the worst tile, the one whose row direction is
furthest from the block median, and it takes the largest holes. It picks a reference for each
map: an unflagged map that covers the same ground, with the same kind of bands if it can, and
nearest in date. It renders both maps on the extent of the flagged map, with the counted tiles
drawn as ticks coloured by their offset, and close-ups of each defect on the same ground in
both maps. The page and its images stay on this machine. A cache folder keeps each rendered
read, so a second build only redraws.
"""

import hashlib
import html
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import rasterio
from PIL import Image, ImageDraw, ImageFont
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform as warp_points
from rasterio.warp import transform_geom

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from flag_sweep import MIN_TILES, axial_offset, flags, typical  # noqa: E402
from sweep import GDAL, tile_direction  # noqa: E402

TURN_SEVERE, RMS_SEVERE, HOLE_SEVERE = 5.0, 3.0, 100.0
HOLE_SHOWN_M2 = 10.0
OVERVIEW_PX, CLOSE_PX, CLOSE_M = 1400, 640, 40.0
MAX_BLOCK_CLOSEUPS, MAX_HOLE_CLOSEUPS = 3, 2
NO_DATA_GREY = 60
# The Big 2026-07-27 joint map was on hold when maps.jsonl was built, so r3 did not read it.
JOINT = "mission-2026-07-27-" + "-".join(f"big-{k}-still-boundary" for k in range(1, 5))
EXTRA = [
    {
        "id": "derived-odm-20260727-" + JOINT,
        "href": "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/UGCS/"
        f"Big-1%2BBig-2%2BBig-3%2BBig-4/2026-07-27/m3m/{JOINT}/odm_orthophoto.cog.tif",
        "bbox": [-122.9094039, 38.4504422, -122.8883536, 38.4643363],
        "route": "Big 1-4 joint",
        "datetime": "2026-07-27T00:00:00Z",
    }
]


def read_jsonl(path):
    """Return the records of a JSON Lines file."""
    return [json.loads(line) for line in open(path) if line.strip()]


def severe(found):
    """Return True when one flag of a map is severe."""
    return any(
        (f["kind"] == "turned" and abs(f["offset"]) > TURN_SEVERE)
        or (f["kind"] == "bent" and f["rms"] > RMS_SEVERE)
        or (f["kind"] == "hole" and f["largest_m2"] > HOLE_SEVERE)
        for f in found
    )


def cmd_maps(out):
    """Write the severe public maps and the extra maps, one per line."""
    maps = {m["id"]: m for m in read_jsonl(HERE / "maps-sweep.jsonl")}
    picked = [
        maps[f["id"]]
        for f in read_jsonl(HERE / "sweep-flags.jsonl")
        if f["id"] in maps and not f["id"].startswith("calibration-") and severe(f["flags"])
    ]
    with open(out, "w") as fh:
        for m in picked + EXTRA:
            fh.write(json.dumps(m) + "\n")
    print(len(picked), "severe maps and", len(EXTRA), "extra")


def display_bands(ds):
    """Return the band numbers to show as red, green, blue, their kind, and the alpha band."""
    names = [(n or "").lower() for n in ds.descriptions]
    interp = [c.name for c in ds.colorinterp]
    alpha = next(
        (i + 1 for i, (n, c) in enumerate(zip(names, interp)) if n == "alpha" or c == "alpha"),
        None,
    )
    if {"nir", "red", "green"} <= set(names):
        return [names.index(b) + 1 for b in ("nir", "red", "green")], "colour infrared", alpha
    if {"red", "green", "blue"} <= set(interp):
        return [interp.index(b) + 1 for b in ("red", "green", "blue")], "natural colour", alpha
    return [1, 1, 1], "grey", alpha


def map_bounds(href):
    """Return the bounds and CRS of a map."""
    with rasterio.Env(**GDAL), rasterio.open(href) as ds:
        return tuple(ds.bounds), ds.crs.to_string()


def crop_direction(data, valid, res):
    """Return the row direction and coherence of the middle of a close-up, or None.

    The band is averaged to about 0.1 m first, the resolution of the sweep.
    """
    h, w = valid.shape
    r0, r1, c0, c1 = h // 8, h - h // 8, w // 8, w - w // 8
    band, ok = data[0, r0:r1, c0:c1].astype(np.float64), valid[r0:r1, c0:c1]
    if ok.mean() < 0.9:
        return None
    band = np.where(ok, band, np.median(band[ok]))
    step = max(1, round(0.1 / res))
    hh, ww = band.shape[0] // step * step, band.shape[1] // step * step
    band = band[:hh, :ww].reshape(hh // step, step, ww // step, step).mean(axis=(1, 3))
    padded = np.pad(band, 1, mode="edge")
    sh = band.shape
    band = sum(padded[dy : dy + sh[0], dx : dx + sh[1]] for dy in range(3) for dx in range(3))
    gy, gx = np.gradient(band / 9.0)
    direction, coherence = tile_direction(gx, gy)
    if direction is None:
        return None
    return round(float(direction), 1), round(float(coherence), 2)


def render(href, bounds, width, height, cache):
    """Read a map on a north-up grid over bounds and stretch it to 8 bits, through the cache.

    Return the image, the validity mask, the kind of bands, and the row direction of the
    middle (None for an overview).
    """
    key = hashlib.sha1(
        json.dumps([href, [round(b, 2) for b in bounds], width, height]).encode()
    )
    path = cache / (key.hexdigest() + ".npz")
    if path.exists():
        saved = np.load(path, allow_pickle=False)
        direction = tuple(saved["direction"]) if saved["direction"].size else None
        return saved["image"], saved["valid"], str(saved["kind"]), direction
    left, bottom, right, top = bounds
    res = (right - left) / width
    with rasterio.Env(**GDAL):
        with rasterio.open(href) as full:
            bands, kind, alpha = display_bands(full)
            native = abs(full.transform.a)
            factors = full.overviews(bands[0])
        level = max(
            (i for i, f in enumerate(factors) if native * f <= res * 1.001), default=None
        )
        options = {} if level is None else {"overview_level": level}
        with rasterio.open(href, **options) as ds:
            grid = Affine(res, 0, left, 0, -res, top)
            with WarpedVRT(
                ds,
                crs=ds.crs,
                transform=grid,
                width=width,
                height=height,
                resampling=Resampling.bilinear,
            ) as vrt:
                data = vrt.read(bands).astype(np.float32)
                if alpha:
                    valid = vrt.read(alpha) > 127
                else:
                    valid = vrt.read_masks(bands[0]) > 0
    valid &= np.isfinite(data).all(axis=0)
    image = np.full((height, width, 3), NO_DATA_GREY, np.uint8)
    if valid.sum() > 50:
        for c in range(3):
            lo, hi = np.percentile(data[c][valid], (2, 98))
            scaled = np.clip((data[c] - lo) / max(hi - lo, 1e-6) * 255, 0, 255)
            image[..., c] = np.where(valid, scaled, NO_DATA_GREY)
    direction = crop_direction(data, valid, res) if width == height == CLOSE_PX else None
    np.savez_compressed(
        path, image=image, valid=valid, kind=kind, direction=np.array(direction or [])
    )
    return image, valid, kind, direction


def font(size):
    """Return the default font at a size."""
    return ImageFont.load_default(size=size)


class Canvas:
    """An image with a north-up ground grid, for drawing in map coordinates."""

    def __init__(self, image, bounds):
        self.image = Image.fromarray(image).convert("RGBA")
        self.layer = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.layer)
        self.bounds = bounds
        self.res = (bounds[2] - bounds[0]) / self.image.width

    def px(self, x, y):
        """Return the pixel position of a map coordinate."""
        return (x - self.bounds[0]) / self.res, (self.bounds[3] - y) / self.res

    def label(self, xy, text, size=16, fill=(255, 255, 255)):
        """Write outlined text at a pixel position."""
        self.draw.text(
            xy, text, font=font(size), fill=fill, stroke_width=3, stroke_fill="black"
        )

    def outlines(self, outlines, highlight):
        """Draw block outlines, the flagged ones in yellow with their names."""
        for name, rings in outlines.items():
            hot = name in highlight
            colour = (255, 225, 0, 255) if hot else (255, 255, 255, 150)
            for ring in rings:
                points = [self.px(x, y) for x, y in ring]
                self.draw.line(points + [points[0]], fill=colour, width=3 if hot else 1)
            if hot and rings:
                xs, ys = zip(*(self.px(x, y) for x, y in rings[0]))
                self.label((sum(xs) / len(xs), sum(ys) / len(ys)), name, 22, (255, 225, 0))

    def ticks(self, tiles, typ, tile_m):
        """Draw each counted tile as a tick along its rows, coloured by its offset."""
        half = 0.38 * tile_m / self.res
        for t in tiles:
            base = typ.get(t["block"])
            if base is None:
                colour = (200, 200, 200, 255)
            else:
                off = abs(axial_offset(t["dir"], base["center"]))
                colour = (
                    (40, 210, 90, 255)
                    if off < 1.5
                    else (255, 165, 0, 255)
                    if off < 4
                    else (240, 40, 40, 255)
                )
            cx, cy = self.px(t["x"], t["y"])
            a = math.radians(t["dir"])
            dx, dy = math.sin(a) * half, -math.cos(a) * half
            self.draw.line([cx - dx, cy - dy, cx + dx, cy + dy], fill=(0, 0, 0, 255), width=6)
            self.draw.line([cx - dx, cy - dy, cx + dx, cy + dy], fill=colour, width=4)

    def box(self, bounds, colour, width=3):
        """Draw a ground rectangle."""
        x0, y0 = self.px(bounds[0], bounds[3])
        x1, y1 = self.px(bounds[2], bounds[1])
        self.draw.rectangle([x0, y0, x1, y1], outline=colour, width=width)

    def marker(self, x, y, number):
        """Draw a numbered close-up marker."""
        cx, cy = self.px(x, y)
        self.draw.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=(0, 0, 0, 200))
        self.draw.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], outline=(0, 230, 255), width=3)
        self.draw.text((cx, cy), str(number), font=font(18), fill="white", anchor="mm")

    def guides(self, direction, spacing):
        """Draw guide lines through the image along a row direction."""
        a = math.radians(direction)
        ux, uy = math.sin(a), -math.cos(a)
        w, h = self.image.size
        reach = math.hypot(w, h)
        for k in (-2, -1, 0, 1, 2):
            ox, oy = w / 2 - uy * k * spacing / self.res, h / 2 + ux * k * spacing / self.res
            line = [ox - ux * reach, oy - uy * reach, ox + ux * reach, oy + uy * reach]
            self.draw.line(line, fill=(0, 230, 255, 170), width=2)

    def scale(self, metres):
        """Draw a scale bar in the lower left."""
        length = metres / self.res
        y = self.image.height - 18
        self.draw.rectangle([12, y - 4, 12 + length, y + 4], fill="white", outline="black")
        self.label((12, y - 28), f"{metres:g} m", 16)

    def save(self, path):
        """Write the image with its drawings as JPEG."""
        Image.alpha_composite(self.image, self.layer).convert("RGB").save(path, quality=86)


def nice_scale(span):
    """Return a round scale bar length near a fifth of a span."""
    target = span / 5
    return max(v for v in (1, 2, 5, 10, 20, 50, 100, 200, 500) if v <= max(target, 1))


def label_of(entry):
    """Return a short name of a map: its route, or its published folder."""
    folder = unquote(entry["href"].split("/PUBLISHED/", 1)[-1].rsplit("/", 1)[0])
    return entry.get("route") or folder, folder


def days(entry):
    """Return the day number of a map's date."""
    return date.fromisoformat(entry["datetime"][:10]).toordinal()


def describe(f, typ):
    """Return one flag as text."""
    if f["kind"] == "turned":
        return f"{f['block']} turned {f['offset']:+.1f}° (usual spread {f['spread']}°)"
    if f["kind"] == "bent":
        return f"{f['block']} bent: RMS {f['rms']}° (usual {f['typical']}°)"
    return f"hole {f['largest_m2']:g} m² ({f['holes']} holes, {f['hole_m2']:g} m² in all)"


def defects_of(row, found, typ):
    """Return the close-up targets of a map: each flagged block's worst tile, then holes."""

    def margin(f):
        t = typ[f["block"]]
        if f["kind"] == "turned":
            return abs(f["offset"]) / max(2.5 * t["spread"], 2.5)
        return f["rms"] / max(2 * t["rms"], t["rms"] + 1.0)

    blocks = [f for f in found if f["kind"] in ("turned", "bent")]
    out, seen = [], set()
    for f in sorted(blocks, key=margin, reverse=True):
        if f["block"] in seen or len(out) == MAX_BLOCK_CLOSEUPS:
            continue
        seen.add(f["block"])
        center = typ[f["block"]]["center"]
        tiles = [t for t in row["tiles"] if t["block"] == f["block"]]
        worst = max(tiles, key=lambda t: abs(axial_offset(t["dir"], center)))
        half = CLOSE_M / 2
        out.append(
            {
                "kind": "block",
                "block": f["block"],
                "flags": [g for g in blocks if g["block"] == f["block"]],
                "x": worst["x"],
                "y": worst["y"],
                "tile": worst,
                "typical": round(center, 1),
                "bounds": [
                    worst["x"] - half,
                    worst["y"] - half,
                    worst["x"] + half,
                    worst["y"] + half,
                ],
            }
        )
    for h in [h for h in row.get("hole_boxes", []) if h["m2"] > HOLE_SHOWN_M2][
        :MAX_HOLE_CLOSEUPS
    ]:
        b = h["bounds"]
        side = min(max(max(b[2] - b[0], b[3] - b[1]) + 20.0, 30.0), 160.0)
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        out.append(
            {
                "kind": "hole",
                "m2": h["m2"],
                "hole": b,
                "x": x,
                "y": y,
                "bounds": [x - side / 2, y - side / 2, x + side / 2, y + side / 2],
            }
        )
    return out


def covers(entry, lon, lat):
    """Return True when a map's bounding box holds a point."""
    b = entry["bbox"]
    return b[0] <= lon <= b[2] and b[1] <= lat <= b[3]


def ranked_references(defect, clean, flagged, crs):
    """Return the clean maps that cover one defect, best first."""
    (lon,), (lat,) = warp_points(crs, "EPSG:4326", [defect["x"]], [defect["y"]])
    found = []
    for row, entry in clean:
        if not covers(entry, lon, lat):
            continue
        if defect["kind"] == "block":
            if row["blocks"].get(defect["block"], {}).get("tiles", 0) < MIN_TILES:
                continue
        same_kind = (row.get("band") == "nir") == (flagged["row"].get("band") == "nir")
        found.append(((not same_kind, abs(days(entry) - days(flagged["entry"]))), row, entry))
    return [(row, entry) for _, row, entry in sorted(found, key=lambda f: f[0])]


def block_outlines(crs):
    """Return each block's outer rings in a CRS."""
    out = {}
    for f in json.load(open(HERE / "blocks.geojson"))["features"]:
        geom = transform_geom("EPSG:4326", crs, f["geometry"])
        polys = (
            geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        )
        out[f["properties"]["boundary_name"]] = [p[0] for p in polys]
    return out


def build_map(n, item, typ, clean, img, cache):
    """Render the overview pair and the close-ups of one map. Return its page record."""
    row, entry, found = item["row"], item["entry"], item["found"]
    crs = row["crs"]
    bounds, _ = map_bounds(entry["href"])
    w_m, h_m = bounds[2] - bounds[0], bounds[3] - bounds[1]
    if w_m >= h_m:
        width, height = OVERVIEW_PX, max(1, round(OVERVIEW_PX * h_m / w_m))
    else:
        width, height = max(1, round(OVERVIEW_PX * w_m / h_m)), OVERVIEW_PX
    defects = defects_of(row, found, typ)
    per_defect = [ranked_references(d, clean, item, crs) for d in defects]
    score = {}
    for refs in per_defect:
        for _, entry_ref in refs[:5]:
            score[entry_ref["id"]] = score.get(entry_ref["id"], 0) + 1
    main_ref = None
    if score:
        best = max(score.values())
        for refs in per_defect:
            for row_ref, entry_ref in refs:
                if score.get(entry_ref["id"]) == best:
                    main_ref = (row_ref, entry_ref)
                    break
            if main_ref:
                break
    outlines = block_outlines(crs)
    flagged_blocks = {f["block"] for f in found if "block" in f}
    image, valid, kind, _ = render(entry["href"], bounds, width, height, cache)
    over = Canvas(image, bounds)
    over.outlines(outlines, flagged_blocks)
    over.ticks(row["tiles"], typ, row["tile_m"])
    for h in row.get("hole_boxes", []):
        if h["m2"] > HOLE_SHOWN_M2:
            over.box(h["bounds"], (255, 0, 255, 255), 3)
    for k, d in enumerate(defects, 1):
        over.box(d["bounds"], (0, 230, 255, 255), 2)
        over.marker(d["x"], d["y"], k)
    over.scale(nice_scale(w_m))
    over.save(img / f"{n:02d}-map.jpg")
    record = {
        "n": n,
        "id": entry["id"],
        "label": label_of(entry)[0],
        "folder": label_of(entry)[1],
        "date": entry["datetime"][:10],
        "kind": kind,
        "flags": [describe(f, typ) for f in found],
        "severe": severe(found),
        "size": [round(w_m), round(h_m)],
        "ref": None,
        "closeups": [],
    }
    if main_ref:
        image_ref, valid_ref, kind_ref, _ = render(
            main_ref[1]["href"], bounds, width, height, cache
        )
        canvas = Canvas(image_ref, bounds)
        canvas.outlines(outlines, flagged_blocks)
        for k, d in enumerate(defects, 1):
            canvas.box(d["bounds"], (0, 230, 255, 255), 2)
            canvas.marker(d["x"], d["y"], k)
        canvas.scale(nice_scale(w_m))
        canvas.save(img / f"{n:02d}-map-ref.jpg")
        record["ref"] = {
            "id": main_ref[1]["id"],
            "label": label_of(main_ref[1])[0],
            "date": main_ref[1]["datetime"][:10],
            "kind": kind_ref,
            "share": round(float(valid_ref.mean()), 2),
        }
    for k, (d, refs) in enumerate(zip(defects, per_defect), 1):
        b = d["bounds"]
        res = (b[2] - b[0]) / CLOSE_PX
        image, valid, kind, direction = render(entry["href"], b, CLOSE_PX, CLOSE_PX, cache)
        canvas = Canvas(image, b)
        if d["kind"] == "block":
            canvas.guides(d["typical"], 8.0)
        else:
            canvas.box(d["hole"], (255, 0, 255, 255), 3)
        canvas.scale(10 if (b[2] - b[0]) < 80 else 20)
        canvas.save(img / f"{n:02d}-c{k}.jpg")
        close = {"k": k, "defect": d, "direction": direction, "ref": None}
        ordered = sorted(
            refs, key=lambda r: r[1]["id"] != (main_ref or (None, {}))[1].get("id")
        )
        for row_ref, entry_ref in ordered[:3]:
            image_ref, valid_ref, kind_ref, dir_ref = render(
                entry_ref["href"], b, CLOSE_PX, CLOSE_PX, cache
            )
            if valid_ref.mean() < 0.5:
                continue
            canvas = Canvas(image_ref, b)
            if d["kind"] == "block":
                canvas.guides(d["typical"], 8.0)
            else:
                canvas.box(d["hole"], (255, 0, 255, 255), 3)
            canvas.scale(10 if (b[2] - b[0]) < 80 else 20)
            canvas.save(img / f"{n:02d}-c{k}-ref.jpg")
            close["ref"] = {
                "label": label_of(entry_ref)[0],
                "date": entry_ref["datetime"][:10],
                "direction": dir_ref,
                "kind": kind_ref,
            }
            break
        close["res_cm"] = round(res * 100, 1)
        record["closeups"].append(close)
    return record


PAGE_STYLE = """
body{font:15px/1.45 system-ui,sans-serif;margin:0;background:#16181c;color:#e8e8e8}
header{padding:16px 24px;background:#22252b;position:sticky;top:0;z-index:5;
  border-bottom:1px solid #333}
h1{font-size:20px;margin:0 0 6px}
main{padding:12px 24px}
.card{background:#1e2126;border:1px solid #333;border-radius:8px;margin:18px 0;padding:14px}
.card h2{font-size:17px;margin:0 0 4px}
.meta{color:#aab;font-size:13px}
.flags span{display:inline-block;background:#3a2a2a;border-radius:4px;padding:1px 7px;
  margin:3px 4px 3px 0;font-size:13px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}
.pair figure{margin:0}.pair img{width:100%;display:block;border-radius:4px}
figcaption{font-size:12.5px;color:#bbc;margin-top:3px}
.close{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px;
  border-top:1px dashed #333;padding-top:10px}
.decide{margin-top:10px;font-size:14px}.decide input[type=text]{width:50%;background:#111;
  color:#eee;border:1px solid #444;padding:3px}
table{border-collapse:collapse;font-size:13px;width:100%}
td,th{border-bottom:1px solid #333;padding:3px 6px;text-align:left;vertical-align:top}
a{color:#7cc4ff}.legend{font-size:13px;color:#ccd}
.sw{display:inline-block;width:22px;height:5px;vertical-align:middle;margin:0 4px}
textarea{width:100%;height:120px;background:#111;color:#eee}
"""

PAGE_SCRIPT = """
const KEY='sweep-review-1222';
const state=JSON.parse(localStorage.getItem(KEY)||'{}');
function save(){localStorage.setItem(KEY,JSON.stringify(state));count();}
function count(){const v=Object.values(state).filter(s=>s.decision);
  document.getElementById('count').textContent=v.length+' decided ('+
  v.filter(s=>s.decision==='rerun').length+' rerun, '+
  v.filter(s=>s.decision==='keep').length+' keep, '+
  v.filter(s=>s.decision==='unsure').length+' unsure)';}
document.querySelectorAll('.decide').forEach(d=>{const id=d.dataset.id;
  const s=state[id]||{};
  d.querySelectorAll('input[type=radio]').forEach(r=>{if(r.value===s.decision)r.checked=true;
    r.addEventListener('change',()=>{state[id]=Object.assign(state[id]||{},{decision:r.value});
      save();});});
  const t=d.querySelector('input[type=text]');t.value=s.note||'';
  t.addEventListener('input',()=>{state[id]=Object.assign(state[id]||{},{note:t.value});
    save();});});
document.querySelectorAll('img[data-swap]').forEach(i=>{const a=i.src,b=i.dataset.swap;
  i.addEventListener('mouseenter',()=>{i.src=b;});
  i.addEventListener('mouseleave',()=>{i.src=a;});});
document.getElementById('export').addEventListener('click',()=>{
  const out=document.getElementById('out');out.value=JSON.stringify(state,null,1);
  out.select();navigator.clipboard&&navigator.clipboard.writeText(out.value);});
count();
"""


def closeup_html(n, c):
    """Return the HTML of one close-up pair."""
    d, e = c["defect"], html.escape
    if d["kind"] == "block":
        here = c["direction"]
        measured = (
            f"rows here {here[0]:+.1f}° (coherence {here[1]})" if here else "rows unclear"
        )
        title = (
            f"{c['k']}. Block {e(d['block'])}, worst tile: {measured}, usual "
            f"{d['typical']:+.1f}°. Sweep tile {d['tile']['dir']:+.1f}°."
        )
    else:
        title = f"{c['k']}. Hole of {d['m2']:g} m² (magenta box)"
    ref = c["ref"]
    if ref:
        rd = ref["direction"]
        ref_text = f"Reference {e(ref['date'])} {e(ref['label'])}" + (
            f": rows {rd[0]:+.1f}° (coherence {rd[1]})" if rd and d["kind"] == "block" else ""
        )
        right = (
            f'<figure><img loading="lazy" src="img/{n:02d}-c{c["k"]}-ref.jpg">'
            f"<figcaption>{ref_text}</figcaption></figure>"
        )
        swap = f' data-swap="img/{n:02d}-c{c["k"]}-ref.jpg"'
    else:
        right, swap = (
            "<figure><figcaption>No clean map covers this spot.</figcaption></figure>",
            "",
        )
    return (
        f'<div class="close"><figure>'
        f'<img loading="lazy" src="img/{n:02d}-c{c["k"]}.jpg"{swap}>'
        f"<figcaption>{title} {c['res_cm']} cm per pixel. Cyan lines follow the usual row "
        f"direction.</figcaption></figure>{right}</div>"
    )


def card_html(r):
    """Return the HTML of one map card."""
    e, n = html.escape, r["n"]
    flags_html = "".join(f"<span>{e(f)}</span>" for f in r["flags"]) or "<span>no flags</span>"
    if r["ref"]:
        ref = r["ref"]
        right = (
            f'<figure><img loading="lazy" src="img/{n:02d}-map-ref.jpg"><figcaption>Reference '
            f"{e(ref['date'])} {e(ref['label'])} ({e(ref['kind'])}), on the same ground. It "
            f"covers {ref['share'] * 100:.0f}% of this extent.</figcaption></figure>"
        )
        swap = f' data-swap="img/{n:02d}-map-ref.jpg"'
    else:
        right, swap = "<figure><figcaption>No clean reference.</figcaption></figure>", ""
    closes = "".join(closeup_html(n, c) for c in r["closeups"])
    error = f"<p>Error: {e(r['error'])}</p>" if r.get("error") else ""
    return (
        f'<section class="card" id="m{n}"><h2>{n}. {e(r["date"])} {e(r["label"])}</h2>'
        f'<div class="meta">{e(r["folder"])} · {r["size"][0]} × {r["size"][1]} m · '
        f'{e(r["kind"])}</div><div class="flags">{flags_html}</div>{error}'
        f'<div class="pair"><figure><img loading="lazy" src="img/{n:02d}-map.jpg"{swap}>'
        "<figcaption>This map. Ticks follow the rows of each 30 m tile. Hover to see the "
        f"reference.</figcaption></figure>{right}</div>{closes}"
        f'<div class="decide" data-id="{e(r["id"])}"><b>Decision:</b> '
        + "".join(
            f'<label><input type="radio" name="d{n}" value="{v}"> {v}</label> '
            for v in ("rerun", "keep", "unsure")
        )
        + ' <input type="text" placeholder="note"></div></section>'
    )


def cmd_build(detail_path, out_dir, workers):
    """Render the review page of the detail results."""
    rows = read_jsonl(HERE / "sweep.jsonl")
    typ = typical(rows)
    maps = {m["id"]: m for m in read_jsonl(HERE / "maps-sweep.jsonl")}
    maps.update({m["id"]: m for m in EXTRA})
    flagged_ids = {f["id"] for f in read_jsonl(HERE / "sweep-flags.jsonl")}
    clean = [
        (row, maps[row["id"]])
        for row in rows
        if row["id"] in maps
        and row["id"] not in flagged_ids
        and not row["id"].startswith("calibration-")
        and "blocks" in row
    ]
    items = []
    for row in read_jsonl(detail_path):
        if "error" in row:
            print("error in detail run:", row["id"], row["error"])
            continue
        found = flags(row, typ)
        extra = row["id"] in {m["id"] for m in EXTRA}
        if severe(found) or extra:
            items.append({"row": row, "entry": maps[row["id"]], "found": found})
    items.sort(key=lambda i: (i["entry"]["datetime"], i["entry"]["id"]))
    out_dir = Path(out_dir)
    img, cache = out_dir / "img", out_dir / "cache"
    img.mkdir(parents=True, exist_ok=True)
    cache.mkdir(exist_ok=True)

    def one(pair):
        n, item = pair
        start = time.monotonic()
        try:
            record = build_map(n, item, typ, clean, img, cache)
        except Exception as error:  # noqa: BLE001 - one bad map must not stop the page
            entry = item["entry"]
            record = {
                "n": n,
                "id": entry["id"],
                "label": label_of(entry)[0],
                "folder": label_of(entry)[1],
                "date": entry["datetime"][:10],
                "kind": "?",
                "flags": [describe(f, typ) for f in item["found"]],
                "severe": True,
                "size": [0, 0],
                "ref": None,
                "closeups": [],
                "error": f"{type(error).__name__}: {error}"[:300],
            }
        print(f"{n:02d} {record['label']} {time.monotonic() - start:.0f} s", flush=True)
        return record

    with ThreadPoolExecutor(workers) as pool:
        records = list(pool.map(one, enumerate(items, 1)))
    toc = "".join(
        f'<tr><td><a href="#m{r["n"]}">{r["n"]}</a></td><td>{html.escape(r["date"])}</td>'
        f"<td>{html.escape(r['label'])}</td><td>{html.escape('; '.join(r['flags']))}</td>"
        f"<td>{html.escape(r['ref']['date'] + ' ' + r['ref']['label']) if r['ref'] else ''}"
        "</td></tr>"
        for r in records
    )
    legend = (
        '<p class="legend">Tick colours give each tile\'s offset from the usual row direction '
        'of its block: <span class="sw" style="background:#28d25a"></span>under 1.5° '
        '<span class="sw" style="background:#ffa500"></span>1.5° to 4° '
        '<span class="sw" style="background:#f02828"></span>over 4°. Yellow outlines mark '
        "flagged blocks, magenta boxes mark holes over 10 m², and numbered cyan squares mark "
        "the close-ups. North is up. Multispectral maps show colour infrared (NIR, red, "
        "green), so plants look red. Each image is stretched on its own, so colours do not "
        "compare between maps.</p>"
    )
    page = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        "<title>Sweep review: worst maps</title>"
        f"<style>{PAGE_STYLE}</style></head><body><header><h1>Sweep review: {len(records)} "
        "maps</h1><div>Mark each map rerun, keep, or unsure. The choices stay in this "
        "browser. "
        '<span id="count"></span> <button id="export">Copy decisions</button></div></header>'
        f"<main>{legend}<table><tr><th>#</th><th>Date</th><th>Map</th><th>Flags</th>"
        f"<th>Reference</th></tr>{toc}</table>"
        + "".join(card_html(r) for r in records)
        + '<h2>Decisions</h2><textarea id="out"></textarea></main>'
        f"<script>{PAGE_SCRIPT}</script></body></html>"
    )
    (out_dir / "index.html").write_text(page)
    (out_dir / "records.json").write_text(json.dumps(records, indent=1, default=str))
    print(len(records), "maps on the page:", out_dir / "index.html")


if __name__ == "__main__":
    if sys.argv[1] == "maps":
        cmd_maps(sys.argv[2])
    elif sys.argv[1] == "build":
        cmd_build(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 6)
    else:
        raise SystemExit(__doc__)
