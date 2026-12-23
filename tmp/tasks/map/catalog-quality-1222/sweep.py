"""Measure row bending and enclosed holes in public derived rasters, block by block.

Usage: python3 sweep.py MAPS.jsonl BLOCKS.geojson OUT.jsonl [WORKERS]

MAPS.jsonl has one map per line with "id" and "href" (an HTTPS or /vsis3/ path to a COG).
BLOCKS.geojson holds the vineyard block outlines in WGS84.

For each map the script reads one vegetation band (NIR, else Green, else band 2) and the
validity mask at 0.1 m, or coarser when the map would exceed MAX_PIXELS. It cuts the render
into 30 m tiles. A tile counts when under 2% of it is invalid and at least 90% of it lies in
one block. For each counted tile it takes the row direction from the gradient structure
tensor (degrees east of north, the same method as row_angle.py), and keeps it when the
coherence reaches COHERENCE_MIN, so bare ground and canopy gaps drop out.

Per block it reports the axial mean direction, and the RMS, 95th percentile, and maximum of
the tile deviations from that mean. Straight rows give a small RMS. A warped map turns its
rows from tile to tile and gives a large RMS.

Holes are invalid areas that do not touch the edge of the render, so valid pixels enclose
them. The script reports their count and area for holes of at least HOLE_MIN_M2.

With SWEEP_DETAIL=1 in the environment, each line also lists the counted tiles (centre in the
map CRS, block, direction, coherence) and the bounding boxes of the largest holes, so a review
can find the defects again.

The script only reads. Each output line is one map, or one error.
"""

import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize, shapes
from rasterio.transform import Affine
from rasterio.warp import transform_geom

RES_M = 0.1
MAX_PIXELS = 1.5e8
TILE_M = 30.0
COHERENCE_MIN = 0.2
BLOCK_SHARE_MIN = 0.9
HOLE_RES_M = 0.5
HOLE_MIN_M2 = 1.0
DETAIL = os.environ.get("SWEEP_DETAIL") == "1"
HOLE_BOXES = 10
GDAL = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "VSI_CACHE": "TRUE",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MULTIPLEX": "YES",
    "GDAL_CACHEMAX": 256,
    "GDAL_HTTP_TIMEOUT": 120,
    "GDAL_HTTP_MAX_RETRY": 4,
    "GDAL_HTTP_RETRY_DELAY": 10,
}


def pick_bands(dataset):
    """Return the vegetation band number, its name, and the alpha band number or None."""
    names = [(n or "").lower() for n in dataset.descriptions]
    # ODM leaves the alpha band without a description, so the colour interpretation finds it.
    alpha = next(
        (
            i + 1
            for i, (n, c) in enumerate(zip(names, dataset.colorinterp))
            if n == "alpha" or c.name == "alpha"
        ),
        None,
    )
    for wanted in ("nir", "green"):
        if wanted in names:
            return names.index(wanted) + 1, wanted, alpha
    return min(2, dataset.count), f"band{min(2, dataset.count)}", alpha


def tile_direction(gx, gy):
    """Return the row direction in degrees east of north and the coherence of one tile."""
    jxx, jyy, jxy = (gx * gx).sum(), (gy * gy).sum(), (gx * gy).sum()
    if jxx + jyy <= 0:
        return None, 0.0
    along = 0.5 * math.atan2(2 * jxy, jxx - jyy) + math.pi / 2
    bearing = math.degrees(math.atan2(math.cos(along), -math.sin(along)))
    return (bearing + 90.0) % 180.0 - 90.0, math.hypot(jxx - jyy, 2 * jxy) / (jxx + jyy)


def axial_stats(angles):
    """Return the axial mean and the RMS, p95, and maximum deviation of row directions."""
    doubled = np.radians(np.asarray(angles) * 2.0)
    mean = 0.5 * math.degrees(math.atan2(np.sin(doubled).mean(), np.cos(doubled).mean()))
    dev = (np.asarray(angles) - mean + 90.0) % 180.0 - 90.0
    return {
        "mean": round(mean, 2),
        "rms": round(float(np.sqrt((dev**2).mean())), 2),
        "p95": round(float(np.percentile(np.abs(dev), 95)), 2),
        "max": round(float(np.abs(dev).max()), 2),
        "tiles": len(angles),
    }


def holes(valid, res):
    """Return the enclosed holes of a validity mask: count, total m2, largest m2, and boxes.

    Each box is (area m2, column min, row min, column max, row max) in pixels of the mask.
    """
    step = max(1, int(round(HOLE_RES_M / res)))
    coarse = valid[: valid.shape[0] // step * step, : valid.shape[1] // step * step]
    coarse = coarse.reshape(coarse.shape[0] // step, step, coarse.shape[1] // step, step).all(
        axis=(1, 3)
    )
    invalid = (~coarse).astype(np.uint8)
    cell = (res * step) ** 2
    found = []
    for geom, _ in shapes(invalid, mask=invalid.astype(bool), connectivity=4):
        ring = np.asarray(geom["coordinates"][0])
        if (
            ring[:, 0].min() <= 0
            or ring[:, 1].min() <= 0
            or ring[:, 0].max() >= invalid.shape[1]
            or ring[:, 1].max() >= invalid.shape[0]
        ):
            continue
        x, y = ring[:, 0], ring[:, 1]
        area = 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))
        for inner in geom["coordinates"][1:]:
            xi, yi = np.asarray(inner)[:, 0], np.asarray(inner)[:, 1]
            area -= 0.5 * abs(np.dot(xi, np.roll(yi, 1)) - np.dot(yi, np.roll(xi, 1)))
        if area * cell >= HOLE_MIN_M2:
            found.append(
                (area * cell, x.min() * step, y.min() * step, x.max() * step, y.max() * step)
            )
    areas = [box[0] for box in found]
    return (
        len(found),
        round(sum(areas), 1),
        round(max(areas, default=0.0), 1),
        sorted(found, reverse=True),
    )


def measure(entry, blocks):
    """Return the measures of one map."""
    with rasterio.Env(**GDAL):
        with rasterio.open(entry["href"]) as full:
            band_no, band_name, alpha = pick_bands(full)
            native = abs(full.transform.a)
            width_m, height_m = full.width * native, full.height * abs(full.transform.e)
            factors = full.overviews(band_no)
            full_transform, full_size, crs = (
                full.transform,
                (full.width, full.height),
                full.crs,
            )
        res = max(RES_M, native, math.sqrt(width_m * height_m / MAX_PIXELS))
        shape = (max(1, int(height_m / res)), max(1, int(width_m / res)))
        # The maps are pixel-interleaved, so a read of one band fetches every band. Open the
        # coarsest overview that is still at least as fine as res, and read the band and the
        # alpha in one pass, so each block comes over the network once.
        level = max(
            (i for i, f in enumerate(factors) if native * f <= res * 1.001), default=None
        )
        options = {} if level is None else {"overview_level": level}
        with rasterio.open(entry["href"], **options) as dataset:
            if alpha:
                pair = dataset.read(
                    [band_no, alpha], out_shape=(2, *shape), resampling=Resampling.average
                ).astype(np.float32)
                band, valid = pair[0], pair[1] > 127
            else:
                band = dataset.read(
                    band_no, out_shape=shape, resampling=Resampling.average
                ).astype(np.float32)
                valid = (
                    dataset.read_masks(band_no, out_shape=shape, resampling=Resampling.nearest)
                    > 0
                )
        valid &= np.isfinite(band)
        transform = full_transform * Affine.scale(
            full_size[0] / shape[1], full_size[1] / shape[0]
        )
    band[~valid] = np.nan
    fill = np.nanmedian(band) if valid.any() else 0.0
    band = np.where(valid, band, fill)
    labels = rasterize(
        [
            (transform_geom("EPSG:4326", crs, f["geometry"]), i + 1)
            for i, f in enumerate(blocks)
        ],
        out_shape=shape,
        transform=transform,
        fill=0,
        dtype="int32",
    )
    # A 3 x 3 box filter on the band evens out pixel noise before the gradients.
    padded = np.pad(band, 1, mode="edge")
    band = (
        sum(
            padded[dy : dy + shape[0], dx : dx + shape[1]]
            for dy in range(3)
            for dx in range(3)
        )
        / 9.0
    )
    gy, gx = np.gradient(band)
    tile = max(8, int(round(TILE_M / res)))
    per_block, tiles = {}, []
    for y in range(0, shape[0] - tile + 1, tile):
        for x in range(0, shape[1] - tile + 1, tile):
            if valid[y : y + tile, x : x + tile].mean() < 0.98:
                continue
            ids, counts = np.unique(labels[y : y + tile, x : x + tile], return_counts=True)
            top = int(ids[counts.argmax()])
            if top == 0 or counts.max() < BLOCK_SHARE_MIN * tile * tile:
                continue
            direction, coherence = tile_direction(
                gx[y : y + tile, x : x + tile], gy[y : y + tile, x : x + tile]
            )
            if direction is not None and coherence >= COHERENCE_MIN:
                per_block.setdefault(top, []).append(direction)
                if DETAIL:
                    cx, cy = transform * (x + tile / 2, y + tile / 2)
                    tiles.append(
                        {
                            "block": blocks[top - 1]["properties"]["boundary_name"],
                            "x": round(cx, 2),
                            "y": round(cy, 2),
                            "dir": round(float(direction), 2),
                            "coh": round(float(coherence), 3),
                        }
                    )
    stats = {
        blocks[k - 1]["properties"]["boundary_name"]: axial_stats(v)
        for k, v in sorted(per_block.items())
        if len(v) >= 4
    }
    count, area, largest, boxes = holes(valid, res)
    result = {
        "id": entry["id"],
        "href": entry["href"],
        "band": band_name,
        "res_m": round(res, 3),
        "overview_level": level,
        "size_m": [round(width_m, 1), round(height_m, 1)],
        "valid_share": round(float(valid.mean()), 4),
        "blocks": stats,
        "holes": count,
        "hole_m2": area,
        "largest_hole_m2": largest,
    }
    if DETAIL:
        result["crs"] = crs.to_string()
        result["tile_m"] = round(tile * res, 2)
        result["tiles"] = tiles
        result["hole_boxes"] = []
        for box_area, c0, r0, c1, r1 in boxes[:HOLE_BOXES]:
            x0, y0 = transform * (c0, r0)
            x1, y1 = transform * (c1, r1)
            result["hole_boxes"].append(
                {
                    "m2": round(box_area, 1),
                    "bounds": [
                        round(min(x0, x1), 2),
                        round(min(y0, y1), 2),
                        round(max(x0, x1), 2),
                        round(max(y0, y1), 2),
                    ],
                }
            )
    return result


def run(entry, blocks):
    """Measure one map and turn an error into a result line with its run time."""
    start = time.monotonic()
    print(time.strftime("%H:%M:%S"), "start", entry["id"], file=sys.stderr, flush=True)
    try:
        result = measure(entry, blocks)
    except Exception as error:  # noqa: BLE001 - one bad map must not stop the sweep
        result = {
            "id": entry["id"],
            "href": entry["href"],
            "error": f"{type(error).__name__}: {error}"[:500],
        }
    result["seconds"] = round(time.monotonic() - start, 1)
    return result


if __name__ == "__main__":
    # Each task carries the outlines, so the module imports without arguments.
    blocks = json.load(open(sys.argv[2]))["features"]
    entries = [json.loads(line) for line in open(sys.argv[1])]
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    with open(sys.argv[3], "w") as out, ProcessPoolExecutor(workers) as pool:
        futures = [pool.submit(run, entry, blocks) for entry in entries]
        for n, future in enumerate(as_completed(futures), 1):
            result = future.result()
            out.write(json.dumps(result) + "\n")
            out.flush()
            # The log keeps every result line, so a lost Pod loses no finished map.
            print("RESULT", json.dumps(result), flush=True)
            print(n, result["id"], result.get("error") or "ok", result["seconds"], flush=True)
