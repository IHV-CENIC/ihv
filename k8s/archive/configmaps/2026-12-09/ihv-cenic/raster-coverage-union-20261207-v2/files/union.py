"""Measure how much of each failed block the same-day public rasters cover together.

For each group, the script builds one grid in UTM zone 10N over the boundary, with 2048 cells
along the longer side. It reads the validity of each same-day raster over the boundary window
at about half the grid cell size, so overviews serve the read. Like the production review, it
reads the one alpha band when there is one, else the band 1 mask, with average resampling and
a 128 threshold. The dataset mask is not used: GDAL gives it from the internal mask before the
alpha band, and that mask can mark the whole raster valid. The script samples the validity at
each grid cell center and reports each raster's share, the union, and a greedy order. It reads
public assets and PostGIS boundaries only, and it writes no record.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import math

from affine import Affine
import numpy as np
import rasterio
from rasterio.enums import ColorInterp, MaskFlags, Resampling
from rasterio.errors import WindowError
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import transform, transform_bounds, transform_geom
from rasterio.windows import Window, from_bounds

from ingestion.spatial.postgis_reference import load_postgis_boundary_records

GRID = 2048
CRS = "EPSG:32610"
ENV = dict(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    GDAL_HTTP_TIMEOUT="60",
    GDAL_HTTP_MAX_RETRY="3",
)


def grid(geometry):
    """Return the transform, shape, and inside mask of one boundary grid."""
    projected = transform_geom("EPSG:4326", CRS, geometry)
    xs, ys = zip(*(point for ring in _rings(projected) for point in ring))
    left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
    cell = max(right - left, top - bottom) / GRID
    width, height = math.ceil((right - left) / cell), math.ceil((top - bottom) / cell)
    affine = from_origin(left, top, cell, cell)
    inside = rasterize([(projected, 1)], out_shape=(height, width), transform=affine, dtype="uint8")
    return affine, (height, width), inside.astype(bool), cell


def _rings(geometry):
    if geometry["type"] == "Polygon":
        return geometry["coordinates"]
    return [ring for polygon in geometry["coordinates"] for ring in polygon]


def sample(uri, affine, shape, cell):
    """Return the valid cells of one raster on the grid, or a reason."""
    height, width = shape
    rows, cols = np.mgrid[0:height, 0:width]
    xs = affine.c + (cols + 0.5) * affine.a
    ys = affine.f + (rows + 0.5) * affine.e
    with rasterio.Env(**ENV), rasterio.open(uri) as src:
        alpha = [i for i, c in enumerate(src.colorinterp, start=1) if c == ColorInterp.alpha]
        masked = MaskFlags.per_dataset in src.mask_flag_enums[0] or src.nodata is not None
        if len(alpha) != 1 and not masked:
            return None, "no_validity_mask"
        bounds = transform_bounds(CRS, src.crs, xs.min(), ys.min(), xs.max(), ys.max())
        window = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
        try:
            window = window.intersection(Window(0, 0, src.width, src.height))
        except WindowError:
            return np.zeros(shape, bool), "outside"
        if window.width <= 0 or window.height <= 0:
            return np.zeros(shape, bool), "outside"
        factor = max(1.0, (cell / 2) / abs(src.res[0]))
        out_shape = (max(1, int(window.height / factor)), max(1, int(window.width / factor)))
        read = dict(window=window, out_shape=out_shape, resampling=Resampling.average)
        if len(alpha) == 1:
            mask = src.read(alpha[0], **read) >= 128
        else:
            mask = src.read_masks(1, **read) >= 128
        window_affine = src.window_transform(window) * Affine.scale(
            window.width / out_shape[1], window.height / out_shape[0]
        )
        if src.crs.to_string() != CRS:
            tx, ty = transform(CRS, src.crs, xs.ravel().tolist(), ys.ravel().tolist())
            px, py = np.array(tx).reshape(shape), np.array(ty).reshape(shape)
        else:
            px, py = xs, ys
        inverse = ~window_affine
        c = np.floor(inverse.a * px + inverse.b * py + inverse.c).astype(np.int64)
        r = np.floor(inverse.d * px + inverse.e * py + inverse.f).astype(np.int64)
        ok = (r >= 0) & (r < out_shape[0]) & (c >= 0) & (c < out_shape[1])
        valid = np.zeros(shape, bool)
        valid[ok] = mask[r[ok], c[ok]]
        return valid, "measured"


def measure(group, boundaries):
    affine, shape, inside, cell = grid(boundaries[group["boundary_id"]])
    total = int(inside.sum())
    result = {**{k: group[k] for k in ("date", "boundary_id")}, "grid_cell_m": round(cell, 4), "boundary_cells": total, "rasters": []}
    valid_by_id = {}
    for raster in group["rasters"]:
        try:
            valid, status = sample(raster["uri"], affine, shape, cell)
        except Exception as error:  # Record the failure and keep the other rasters.
            valid, status = None, "error %s: %s" % (type(error).__name__, str(error)[:200])
        entry = {"id": raster["id"], "status": status, "audit_percent": raster.get("audit_percent")}
        if valid is not None:
            valid &= inside
            entry["grid_percent"] = round(100 * valid.sum() / total, 2)
            if valid.any():
                valid_by_id[raster["id"]] = valid
        result["rasters"].append(entry)
    union = np.zeros(shape, bool)
    for valid in valid_by_id.values():
        union |= valid
    result["union_percent"] = round(100 * union.sum() / total, 2)
    order, covered, left = [], np.zeros(shape, bool), dict(valid_by_id)
    while left:
        best = max(left, key=lambda key: int((left[key] & ~covered).sum()))
        gain = int((left[best] & ~covered).sum())
        if gain == 0:
            break
        covered |= left.pop(best)
        order.append({"id": best, "cumulative_percent": round(100 * covered.sum() / total, 2)})
    result["greedy"] = order
    return result


def main():
    groups = json.load(open("/inputs/groups.json"))
    records = load_postgis_boundary_records()
    boundaries = {str(r["boundary_id"]): r["geometry"] for r in records}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in pool.map(lambda g: measure(g, boundaries), groups):
            print(json.dumps(row), flush=True)


main()
