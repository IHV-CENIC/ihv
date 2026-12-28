"""Check that the reflectance factors change our maps only as their scale predicts.

``map_reflectance_verify_job`` runs :func:`verify` in a Dagster run, and the command runs one
check. Each result is JSON:

- ``loo``: for each survey flight with a panel, the error of the medians of the other
  flights against its own factors, and the NDVI change that the error gives a pixel.
- ``seams``: two maps of neighbouring flights of one block, before scaling. On their overlap,
  the step between the flights in each band and in NDVI, before and after the factors of each
  flight. A map of both flights has this step at its seam, as ODM blends their photos. The
  factors pass when no band step grows past :data:`SEAM_NOISE`.
- ``rows``: one block in a map before and after scaling. Over the vine canopy, the pixels of
  the block whose NDVI before scaling is in the top 40%, the median of each band and of NDVI.
  A band should scale by its factor. NDVI changes by what the ratio of the NIR and red
  factors predicts, and the canopy keeps the order of its NDVI (rank correlation near 1).

The block outlines come from the ``vineyard_block`` boundaries of the live PostGIS catalog, as
in the orthophoto review. ``--blocks-geojson`` reads a FeatureCollection instead.

Recovery commands, where the catalog and S3 are reachable::

    python -m ingestion.odm.direct.reflectance_verify loo
    python -m ingestion.odm.direct.reflectance_verify seams A.tif B.tif \\
        --factors-a '{"G": 5.3, ...}' --factors-b '{"G": 5.0, ...}'
    python -m ingestion.odm.direct.reflectance_verify rows BEFORE.tif AFTER.tif --block P \\
        [--factors '{"G": 5.3, ...}'] [--blocks-geojson PATH]

A path can be a local file, an HTTPS URL, or an ``s3://`` URI. The seams check decimates each
read to at most 2048 pixels on its longer side. The rows check reads full pixels in windows of
a block, at most 2048 by 2048 pixels in all, as the overviews of a COG before and after can
come from different methods. So a check needs little memory. The windows of a long block side
start on the tile grid of the map before, so they read whole tiles. :func:`verify` checks
:data:`MAP_WORKERS` maps at once, as each check waits on S3 for most of its time.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import threading
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.enums import ColorInterp  # type: ignore[import-untyped]
from rasterio.features import (  # type: ignore[import-untyped]
    bounds as geometry_bounds,
    rasterize,
)
from rasterio.transform import (  # type: ignore[import-untyped]
    from_bounds as transform_from_bounds,
)
from rasterio.warp import transform_geom  # type: ignore[import-untyped]
from rasterio.windows import Window, from_bounds  # type: ignore[import-untyped]

from ingestion.odm.direct import reflectance_table
from ingestion.odm.direct.orthophoto_quality_review import (
    BlockOutline,
    gdal_options,
    gdal_source,
    load_block_outlines,
)
from ingestion.odm.direct.reflectance_scale import (
    METADATA_KEY,
    METHOD,
    ScaleRefusal,
    band_map,
)

MAX_SIDE = 2048
# Along a side of a block longer than MAX_SIDE, the rows check reads 4 windows of 512 pixels.
SAMPLE_SIDE = 512
SAMPLES = 4
CANOPY_QUANTILE = 0.6
# A band median over the canopy must change by its factor within 2%.
RATIO_TOLERANCE = 0.02
# NDVI after the scale must match the NDVI that the factors predict within 0.01.
NDVI_TOLERANCE = 0.01
MIN_CORRELATION = 0.98
MIN_NDVI_SPREAD = 1e-4
MIN_CANOPY_PIXELS = 200
# The scale clips at 1.0, as ODM does. A block with more than 1% of its pixels at 1.0 holds
# source values that no reflectance explains.
MAX_CLIPPED_SHARE = 0.01
# A seam step of 3% or less is within the noise of the overlap.
SEAM_NOISE = 0.03
# The rows checks of this many maps run at once. Each one waits on S3 for most of its time.
MAP_WORKERS = 4


class TileGrid(NamedTuple):
    """The tiles of a raster: the corner where they start and the size of one, in CRS units."""

    left: float
    top: float
    width: float
    height: float


def tile_grid(src: Any) -> TileGrid:
    """Return the tile grid of an open raster."""

    rows, cols = src.block_shapes[0]
    return TileGrid(
        src.transform.c,
        src.transform.f,
        cols * abs(src.transform.a),
        rows * abs(src.transform.e),
    )


def _read(
    path: str, bounds: Sequence[float], shape: tuple[int, int]
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Return the bands of a map over bounds at shape, and the mask of its valid pixels.

    The part of bounds outside the map reads 0, which the mask leaves out. We open the
    overview with the largest step that does not pass the step of shape, read whole pixels of
    it as they are, and take the nearest of them for each pixel of shape. GDAL itself never
    resamples. Its resampling takes a slow general path for a window at a fraction of a
    pixel, and the window of an overview is always at a fraction, as the ratio of a COG to its
    overview is not quite 2. On December 25 one 835 by 835 window of a Big route COG in S3
    took 266 s of CPU that way, and 4 s read as whole pixels of the overview.
    """

    with rasterio.open(path) as src:
        bands = band_map(src.descriptions, src.colorinterp)
        alpha = next(
            (i for i, c in enumerate(src.colorinterp, start=1) if c == ColorInterp.alpha), None
        )
        nodata = src.nodata
        step = from_bounds(*bounds, transform=src.transform).width / shape[1]
        levels = [i for i, f in enumerate(src.overviews(1)) if f <= step * (1 + 1e-6)]
    options = {"overview_level": levels[-1]} if levels else {}
    with rasterio.open(path, **options) as src:
        pixels = np.zeros((src.count, *shape), dtype=np.float32)
        window = from_bounds(*bounds, transform=src.transform)
        # The pixel of the opened level nearest to the centre of each pixel of shape.
        cols = np.floor(
            window.col_off + (np.arange(shape[1]) + 0.5) * window.width / shape[1]
        ).astype(int)
        rows = np.floor(
            window.row_off + (np.arange(shape[0]) + 0.5) * window.height / shape[0]
        ).astype(int)
        inside_cols = np.flatnonzero((cols >= 0) & (cols < src.width))
        inside_rows = np.flatnonzero((rows >= 0) & (rows < src.height))
        if inside_cols.size and inside_rows.size:
            left, right = cols[inside_cols[0]], cols[inside_cols[-1]] + 1
            top, bottom = rows[inside_rows[0]], rows[inside_rows[-1]] + 1
            block = src.read(window=Window(left, top, right - left, bottom - top))
            pixels[:, inside_rows[:, None], inside_cols[None, :]] = block[
                :, rows[inside_rows][:, None] - top, cols[inside_cols][None, :] - left
            ]
    mask = np.ones(shape, dtype=bool)
    if alpha is not None:
        mask &= pixels[alpha - 1] > 0
    data = {name: pixels[index - 1] for index, name in bands.items()}
    for values in data.values():
        mask &= np.isfinite(values) & (values > 0)
        if nodata is not None and not math.isnan(nodata):
            mask &= values != nodata
    return data, mask


def _shape(bounds: Sequence[float], resolution: float) -> tuple[int, int]:
    """Return a raster shape of at most :data:`MAX_SIDE` pixels over bounds.

    The shape halves the map a whole number of times, rounded down, as each overview of a COG
    halves the one before it. So GDAL reads that overview, and not the tiles of the finer
    level below it.
    """

    width = (bounds[2] - bounds[0]) / resolution
    height = (bounds[3] - bounds[1]) / resolution
    need = max(width, height) / MAX_SIDE
    scale = 1.0 if need <= 1.0 else 2.0 ** math.ceil(math.log2(need))
    # The small term keeps a side of 199.9999999 pixels at 200.
    return (
        max(1, math.floor(height / scale + 1e-6)),
        max(1, math.floor(width / scale + 1e-6)),
    )


def _spans(
    low: float, high: float, resolution: float, tiles: tuple[float, float] | None = None
) -> list[tuple[float, float, int]]:
    """Return the full-resolution spans of one side of a block, with their pixel counts.

    A long side takes spans at even steps. Given the edge and the size of the tiles along the
    side, each of these spans starts at the tile edge nearest its step. A span of
    :data:`SAMPLE_SIDE` pixels then reads whole tiles. A span off the grid reads parts of
    twice as many tiles along the side, and GDAL fetches each tile whole.
    """

    pixels = max(1, math.floor((high - low) / resolution + 1e-6))
    if pixels <= MAX_SIDE:
        return [(low, low + pixels * resolution, pixels)]
    step = (high - low) / SAMPLES
    side = SAMPLE_SIDE * resolution
    starts = [low + (index + 0.5) * step - side / 2 for index in range(SAMPLES)]
    if tiles:
        edge, size = tiles
        starts = [edge + round((start - edge) / size) * size for start in starts]
    return [(start, start + side, SAMPLE_SIDE) for start in starts]


def sample_windows(
    bounds: Sequence[float], resolution: float, grid: TileGrid | None = None
) -> list[tuple[tuple[float, float, float, float], tuple[int, int]]]:
    """Return windows of full pixels over bounds, each with its shape.

    A side of at most :data:`MAX_SIDE` pixels takes one span. A longer side takes
    :data:`SAMPLES` spans of :data:`SAMPLE_SIDE` pixels at even steps, 2048 pixels in all. So
    the windows hold at most 2048 by 2048 pixels. With a grid, each span of a longer side
    starts at a tile edge, at most half a tile from its step.
    """

    left, bottom, right, top = bounds
    columns = (grid.left, grid.width) if grid else None
    rows_of_tiles = (grid.top, grid.height) if grid else None
    return [
        ((x0, y0, x1, y1), (rows, cols))
        for y0, y1, rows in _spans(bottom, top, resolution, rows_of_tiles)
        for x0, x1, cols in _spans(left, right, resolution, columns)
    ]


def _ranks(values: np.ndarray) -> np.ndarray:
    """Return the rank of each value from 1, with equal values at their mean rank."""

    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    return (ends - (counts - 1) / 2.0)[inverse]


def rank_correlation(a: np.ndarray, b: np.ndarray) -> float:
    """Return the Spearman correlation of two arrays, 1 when b rises with a."""

    return float(np.corrcoef(_ranks(a), _ranks(b))[0, 1])


def ndvi(bands: Mapping[str, np.ndarray], factors: Mapping[str, float] | None = None):
    """Return the NDVI of bands, after the factors when given."""

    nir = bands["NIR"] * (factors["NIR"] if factors else 1.0)
    red = bands["R"] * (factors["R"] if factors else 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (nir - red) / (nir + red)


def seam_steps(
    path_a: str,
    path_b: str,
    factors_a: Mapping[str, float],
    factors_b: Mapping[str, float],
) -> dict[str, Any]:
    """Return the step from map A to map B on their overlap, before and after the factors.

    Raises:
        ValueError: If the maps have other coordinate systems or do not overlap.
    """

    with rasterio.open(path_a) as a, rasterio.open(path_b) as b:
        if a.crs != b.crs:
            raise ValueError("the two maps have other coordinate systems")
        bounds = (
            max(a.bounds.left, b.bounds.left),
            max(a.bounds.bottom, b.bounds.bottom),
            min(a.bounds.right, b.bounds.right),
            min(a.bounds.top, b.bounds.top),
        )
        resolution = max(abs(a.transform.a), abs(b.transform.a))
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise ValueError("the two maps do not overlap")
    shape = _shape(bounds, resolution)
    bands_a, mask_a = _read(path_a, bounds, shape)
    bands_b, mask_b = _read(path_b, bounds, shape)
    both = mask_a & mask_b
    if not both.any():
        raise ValueError("the two maps have no valid pixel in common")
    steps = {}
    for band in bands_a:
        median_a = float(np.median(bands_a[band][both]))
        median_b = float(np.median(bands_b[band][both]))
        steps[band] = {
            "before": round(median_b / median_a - 1.0, 4),
            "after": round(
                (median_b * factors_b[band]) / (median_a * factors_a[band]) - 1.0, 4
            ),
        }
    ndvi_steps = {
        "before": round(
            float(np.median(ndvi(bands_b)[both]) - np.median(ndvi(bands_a)[both])), 4
        ),
        "after": round(
            float(
                np.median(ndvi(bands_b, factors_b)[both])
                - np.median(ndvi(bands_a, factors_a)[both])
            ),
            4,
        ),
    }
    return {
        "overlap_bounds": [round(value, 2) for value in bounds],
        "overlap_pixels": int(both.sum()),
        "pixel_size_m": round((bounds[2] - bounds[0]) / shape[1], 3),
        "band_steps": steps,
        "ndvi_step": ndvi_steps,
    }


def block_outline(name: str, outlines: Sequence[BlockOutline]) -> dict[str, Any]:
    """Return the WGS84 geometry of a vineyard block by its name."""

    for outline in outlines:
        if outline.name == name:
            return dict(outline.geometry)
    raise ValueError(f"the catalog has no vineyard block {name!r}")


def row_medians(
    before: str,
    after: str,
    geometry: Mapping[str, Any],
    factors: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Return the band and NDVI medians over the canopy of one block, before and after.

    Args:
        before: Map before scaling.
        after: Map after scaling, by the post-ODM scale or a rerun with per-photo factors.
        geometry: WGS84 polygon of the block.
        factors: Factors of the map, to predict the NDVI after from the map before.

    Returns:
        The canopy pixel count, the median of each band and its ratio, and the NDVI medians,
        their predicted value, and the rank correlation of NDVI before and after. A pixel at
        1.0 in a band after holds no ratio, so the values leave it out, and ``clipped_share``
        gives the share of such pixels in the block.
    """

    with rasterio.open(before) as src:
        projected = transform_geom("EPSG:4326", src.crs, dict(geometry))
        resolution = abs(src.transform.a)
        grid = tile_grid(src)
    reads: list[tuple[dict[str, np.ndarray], dict[str, np.ndarray]]] = []
    pixels = clipped_pixels = 0
    for bounds, shape in sample_windows(geometry_bounds(projected), resolution, grid):
        transform = transform_from_bounds(*bounds, shape[1], shape[0])
        inside = rasterize([(projected, 1)], out_shape=shape, transform=transform).astype(bool)
        window_before, mask_before = _read(before, bounds, shape)
        window_after, mask_after = _read(after, bounds, shape)
        valid = inside & mask_before & mask_after
        clipped = valid & np.any([values >= 1.0 for values in window_after.values()], axis=0)
        pixels += int(valid.sum())
        clipped_pixels += int(clipped.sum())
        valid &= ~clipped
        reads.append(
            (
                {band: values[valid] for band, values in window_before.items()},
                {band: values[valid] for band, values in window_after.items()},
            )
        )
    bands_before = {band: np.concatenate([b[band] for b, _ in reads]) for band in reads[0][0]}
    bands_after = {band: np.concatenate([a[band] for _, a in reads]) for band in reads[0][1]}
    if not bands_before["NIR"].size:
        raise ValueError("the block has no valid pixel in both maps")
    ndvi_before = ndvi(bands_before)
    canopy = ndvi_before >= np.quantile(ndvi_before, CANOPY_QUANTILE)
    ndvi_after = ndvi(bands_after)
    result: dict[str, Any] = {
        "canopy_pixels": int(canopy.sum()),
        "clipped_share": round(clipped_pixels / pixels, 4),
        "bands": {},
    }
    for band in bands_before:
        median_before = float(np.median(bands_before[band][canopy]))
        median_after = float(np.median(bands_after[band][canopy]))
        result["bands"][band] = {
            "before": round(median_before, 5),
            "after": round(median_after, 5),
            "ratio": round(median_after / median_before, 4),
            **({"factor": factors[band]} if factors else {}),
        }
    # The correlation needs NDVI to vary over the canopy, else it is None.
    varies = min(np.std(ndvi_before[canopy]), np.std(ndvi_after[canopy])) > MIN_NDVI_SPREAD
    result["ndvi"] = {
        "before": round(float(np.median(ndvi_before[canopy])), 4),
        "after": round(float(np.median(ndvi_after[canopy])), 4),
        "correlation": (
            round(rank_correlation(ndvi_before[canopy], ndvi_after[canopy]), 4)
            if varies
            else None
        ),
    }
    if factors:
        result["ndvi"]["predicted_after"] = round(
            float(np.median(ndvi(bands_before, factors)[canopy])), 4
        )
    return result


def row_problems(result: Mapping[str, Any], factors: Mapping[str, float]) -> list[str]:
    """Return what in one rows result the factors do not explain, or nothing."""

    problems = []
    if result.get("clipped_share", 0.0) > MAX_CLIPPED_SHARE:
        problems.append(f"{result['clipped_share']:.1%} of the block clips at 1.0")
    for band, values in result["bands"].items():
        if abs(values["ratio"] / factors[band] - 1.0) > RATIO_TOLERANCE:
            problems.append(f"{band} changed by {values['ratio']}, not {factors[band]}")
    ndvi_values = result["ndvi"]
    if abs(ndvi_values["after"] - ndvi_values["predicted_after"]) > NDVI_TOLERANCE:
        problems.append(
            f"NDVI {ndvi_values['after']} after, {ndvi_values['predicted_after']} predicted"
        )
    if ndvi_values["correlation"] is not None and ndvi_values["correlation"] < MIN_CORRELATION:
        problems.append(f"NDVI correlation {ndvi_values['correlation']}")
    return problems


def seam_problems(result: Mapping[str, Any]) -> list[str]:
    """Return each band whose seam step grows past the noise with the factors."""

    return [
        f"{band} step {steps['before']} before, {steps['after']} after"
        for band, steps in result["band_steps"].items()
        if abs(steps["after"]) > max(abs(steps["before"]), SEAM_NOISE)
    ]


def _blocks_over(path: str, outlines: Sequence[BlockOutline]) -> list[BlockOutline]:
    """Return the blocks whose bounds meet the bounds of a map."""

    with rasterio.open(path) as src:
        left, bottom, right, top = src.bounds
        crs = src.crs
    found = []
    for outline in outlines:
        x0, y0, x1, y1 = geometry_bounds(
            transform_geom("EPSG:4326", crs, dict(outline.geometry))
        )
        if x0 < right and x1 > left and y0 < top and y1 > bottom:
            found.append(outline)
    return found


def scaled_map_rows(
    record: Mapping[str, Any], outlines: Sequence[BlockOutline]
) -> dict[str, Any]:
    """Run the rows check on each block of a map that the post-ODM scale calibrated.

    Args:
        record: Catalog record with ``processing_metadata.reflectance_calibration``.
        outlines: Vineyard block outlines.

    Returns:
        ``pass``, ``flag`` with the problems of each block, or ``no_blocks`` when no block
        has enough canopy in both maps.
    """

    calibration = (record.get("processing_metadata") or {}).get(METADATA_KEY) or {}
    result: dict[str, Any] = {"dataset_id": record["dataset_id"], "check": "rows"}
    if calibration.get("method") != METHOD:
        return {**result, "status": "not_scaled"}
    before = gdal_source(str(calibration["unscaled_storage_uri"]))
    after = gdal_source(str(record["storage_uri"]))
    # The scale multiplies the old COG. It equals the factors unless ODM applied factors first.
    factors = calibration.get("scale") or calibration["factors"]
    blocks = {}
    for outline in _blocks_over(before, outlines):
        try:
            rows = row_medians(before, after, outline.geometry, factors)
        except ValueError:
            continue
        if rows["canopy_pixels"] < MIN_CANOPY_PIXELS:
            continue
        blocks[outline.name] = {**rows, "problems": row_problems(rows, factors)}
    flagged = sorted(name for name, rows in blocks.items() if rows["problems"])
    status = "flag" if flagged else ("pass" if blocks else "no_blocks")
    return {**result, "status": status, "flagged_blocks": flagged, "blocks": blocks}


def _seam_side(runtime: Any, dataset_id: str) -> tuple[str, dict[str, float]]:
    """Return the map of a dataset before its factors, and its factors."""

    record = runtime.record(dataset_id)
    calibration = (record.get("processing_metadata") or {}).get(METADATA_KEY) or {}
    scaled = calibration.get("method") == METHOD
    plan = calibration if scaled else runtime.plan(dataset_id)
    if plan.get("odm_factors"):
        raise ValueError(
            f"{dataset_id} holds the factors of its ODM run, with no map before them"
        )
    source = calibration["unscaled_storage_uri"] if scaled else record["storage_uri"]
    return gdal_source(str(source)), dict(plan["factors"])


def seam_check(runtime: Any, dataset_a: str, dataset_b: str) -> dict[str, Any]:
    """Run the seams check on two maps of neighbouring flights, by their datasets."""

    result: dict[str, Any] = {"check": "seams", "dataset_ids": [dataset_a, dataset_b]}
    try:
        path_a, factors_a = _seam_side(runtime, dataset_a)
        path_b, factors_b = _seam_side(runtime, dataset_b)
        steps = seam_steps(path_a, path_b, factors_a, factors_b)
    except (ScaleRefusal, ValueError, FileNotFoundError) as error:
        return {**result, "status": "error", "detail": str(error)}
    problems = seam_problems(steps)
    return {**result, **steps, "status": "flag" if problems else "pass", "problems": problems}


def _map_rows(
    runtime: Any,
    outlines: Sequence[BlockOutline],
    catalog: threading.Lock,
    dataset_id: str,
) -> dict[str, Any]:
    """Run the rows check of one map in a worker thread.

    rasterio keeps the GDAL settings of each thread apart, so the worker opens its own
    environment. The workers share one catalog connection, so they read it under the lock.
    """

    try:
        with catalog:
            record = runtime.record(dataset_id)
        with rasterio.Env(**gdal_options()):
            return scaled_map_rows(record, outlines)
    except (ValueError, FileNotFoundError, rasterio.errors.RasterioIOError) as error:
        return {
            "check": "rows",
            "dataset_id": dataset_id,
            "status": "error",
            "detail": str(error),
        }


def verify(
    runtime: Any,
    *,
    dataset_ids: Sequence[str],
    seam_pairs: Sequence[Sequence[str]] = (),
    loo: bool = True,
    outlines_loader: Any = load_block_outlines,
    workers: int = MAP_WORKERS,
) -> dict[str, Any]:
    """Run the checks of a Dagster run and return their results.

    Args:
        runtime: Catalog reads and scale plans, as ``reflectance_scale`` gives them.
        dataset_ids: Scaled maps for the rows check.
        seam_pairs: Datasets of two neighbouring flights for each seams check.
        loo: Whether to add the leave-one-out check of the survey medians.
        outlines_loader: Returns the vineyard block outlines.
        workers: Maps whose rows checks run at once.

    Returns:
        The ``status`` of each check, the count of each status, and the results, with the
        rows checks in the order of ``dataset_ids``.
    """

    checks: list[dict[str, Any]] = []
    with rasterio.Env(**gdal_options()):
        if dataset_ids:
            rows = partial(_map_rows, runtime, outlines_loader(), threading.Lock())
            with ThreadPoolExecutor(max_workers=workers) as pool:
                checks.extend(pool.map(rows, dict.fromkeys(dataset_ids)))
        for dataset_a, dataset_b in seam_pairs:
            checks.append(seam_check(runtime, dataset_a, dataset_b))
    result: dict[str, Any] = {"checks": checks}
    if loo:
        result["leave_one_out"] = reflectance_table.leave_one_out(
            reflectance_table.load_survey()
        )["summary"]
    counts: dict[str, int] = {}
    for check in checks:
        counts[check["status"]] = counts.get(check["status"], 0) + 1
    result["counts"] = dict(sorted(counts.items()))
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run one check and print its result as JSON."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="check", required=True)
    sub.add_parser("loo")
    seams = sub.add_parser("seams")
    seams.add_argument("map_a")
    seams.add_argument("map_b")
    seams.add_argument("--factors-a", type=json.loads, required=True)
    seams.add_argument("--factors-b", type=json.loads, required=True)
    rows = sub.add_parser("rows")
    rows.add_argument("before")
    rows.add_argument("after")
    rows.add_argument("--block", required=True)
    rows.add_argument("--factors", type=json.loads)
    rows.add_argument("--blocks-geojson", type=Path)
    args = parser.parse_args(argv)
    if args.check == "loo":
        result = reflectance_table.leave_one_out(reflectance_table.load_survey())
    else:
        with rasterio.Env(**gdal_options()):
            if args.check == "seams":
                result = seam_steps(
                    gdal_source(args.map_a),
                    gdal_source(args.map_b),
                    args.factors_a,
                    args.factors_b,
                )
            else:
                geometry = block_outline(args.block, load_block_outlines(args.blocks_geojson))
                result = row_medians(
                    gdal_source(args.before), gdal_source(args.after), geometry, args.factors
                )
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
