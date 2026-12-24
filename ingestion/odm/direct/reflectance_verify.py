"""Check that the reflectance factors change our maps only as their scale predicts.

Three checks, each printed as JSON:

- ``loo``: for each survey flight with a panel, the error of the medians of the other
  flights against its own factors, and the NDVI change that the error gives a pixel.
- ``seams``: two maps of neighbouring flights of one block, before scaling. On their overlap,
  the step between the flights in each band and in NDVI, before and after the factors of each
  flight. A map of both flights has this step at its seam, as ODM blends their photos.
- ``rows``: one block in a map before and after scaling. Over the vine canopy, the pixels of
  the block whose NDVI before scaling is in the top 40%, the median of each band and of NDVI.
  A band should scale by its factor. NDVI changes by what the ratio of the NIR and red
  factors predicts, and the canopy keeps its NDVI pattern (correlation near 1).

Usage::

    python -m ingestion.odm.direct.reflectance_verify loo
    python -m ingestion.odm.direct.reflectance_verify seams A.tif B.tif \\
        --factors-a '{"G": 5.3, ...}' --factors-b '{"G": 5.0, ...}'
    python -m ingestion.odm.direct.reflectance_verify rows BEFORE.tif AFTER.tif --block P \\
        [--factors '{"G": 5.3, ...}']

A path can be a local file or a GDAL-readable HTTPS URL. Each read is decimated to at most
2048 pixels on its longer side, so a check needs little memory.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.enums import ColorInterp, Resampling  # type: ignore[import-untyped]
from rasterio.features import (  # type: ignore[import-untyped]
    bounds as geometry_bounds,
    rasterize,
)
from rasterio.transform import (  # type: ignore[import-untyped]
    from_bounds as transform_from_bounds,
)
from rasterio.warp import transform_geom  # type: ignore[import-untyped]
from rasterio.windows import from_bounds  # type: ignore[import-untyped]

from ingestion.odm.direct import reflectance_table
from ingestion.odm.direct.reflectance_scale import band_map

BOUNDARIES = Path(__file__).resolve().parents[3] / "map/frontend/public/boundaries.geojson"
MAX_SIDE = 2048
CANOPY_QUANTILE = 0.6


def _read(
    path: str, bounds: Sequence[float], shape: tuple[int, int]
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Return the bands of a map over bounds at shape, and the mask of its valid pixels."""

    with rasterio.open(path) as src:
        bands = band_map(src.descriptions, src.colorinterp)
        alpha = next(
            (i for i, c in enumerate(src.colorinterp, start=1) if c == ColorInterp.alpha), None
        )
        window = from_bounds(*bounds, transform=src.transform)
        pixels = src.read(
            window=window,
            out_shape=(src.count, *shape),
            boundless=True,
            fill_value=0,
            resampling=Resampling.nearest,
        ).astype("float64")
        nodata = src.nodata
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
    """Return a raster shape of at most :data:`MAX_SIDE` pixels over bounds."""

    width = (bounds[2] - bounds[0]) / resolution
    height = (bounds[3] - bounds[1]) / resolution
    scale = max(1.0, max(width, height) / MAX_SIDE)
    return max(1, round(height / scale)), max(1, round(width / scale))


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


def block_polygon(name: str, path: Path = BOUNDARIES) -> dict[str, Any]:
    """Return the WGS84 geometry of a block or route of our boundary export."""

    export = json.loads(path.read_text(encoding="utf-8"))
    for feature in export["features"]:
        if feature["properties"].get("boundary_name") == name:
            return dict(feature["geometry"])
    raise ValueError(f"the boundary export has no block {name!r}")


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
        their predicted value, and the correlation of NDVI before and after.
    """

    with rasterio.open(before) as src:
        projected = transform_geom("EPSG:4326", src.crs, dict(geometry))
        resolution = abs(src.transform.a)
    bounds = geometry_bounds(projected)
    shape = _shape(bounds, resolution)
    transform = transform_from_bounds(*bounds, shape[1], shape[0])
    inside = rasterize([(projected, 1)], out_shape=shape, transform=transform).astype(bool)
    bands_before, mask_before = _read(before, bounds, shape)
    bands_after, mask_after = _read(after, bounds, shape)
    valid = inside & mask_before & mask_after
    if not valid.any():
        raise ValueError("the block has no valid pixel in both maps")
    ndvi_before = ndvi(bands_before)
    canopy = valid & (ndvi_before >= np.quantile(ndvi_before[valid], CANOPY_QUANTILE))
    ndvi_after = ndvi(bands_after)
    result: dict[str, Any] = {"canopy_pixels": int(canopy.sum()), "bands": {}}
    for band in bands_before:
        median_before = float(np.median(bands_before[band][canopy]))
        median_after = float(np.median(bands_after[band][canopy]))
        result["bands"][band] = {
            "before": round(median_before, 5),
            "after": round(median_after, 5),
            "ratio": round(median_after / median_before, 4),
            **({"factor": factors[band]} if factors else {}),
        }
    result["ndvi"] = {
        "before": round(float(np.median(ndvi_before[canopy])), 4),
        "after": round(float(np.median(ndvi_after[canopy])), 4),
        "correlation": round(
            float(np.corrcoef(ndvi_before[canopy], ndvi_after[canopy])[0, 1]), 4
        ),
    }
    if factors:
        result["ndvi"]["predicted_after"] = round(
            float(np.median(ndvi(bands_before, factors)[canopy])), 4
        )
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
    args = parser.parse_args(argv)
    if args.check == "loo":
        result = reflectance_table.leave_one_out(reflectance_table.load_survey())
    elif args.check == "seams":
        result = seam_steps(args.map_a, args.map_b, args.factors_a, args.factors_b)
    else:
        result = row_medians(args.before, args.after, block_polygon(args.block), args.factors)
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
