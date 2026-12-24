"""Review one finished orthophoto for holes in vineyard blocks and geometric disagreement.

Its Kubernetes Job, which ``orthophoto_quality_job`` renders, runs::

    python -m ingestion.odm.direct.orthophoto_quality_review --orthophoto SOURCE
        --output LOCATION [--dataset-id ID --capture-date YYYY-MM-DD --modality NAME]
        [--reference SOURCE] [--blocks-geojson PATH]

A source is a local path, an HTTPS URL, or an ``s3://`` URI, which GDAL reads through
``/vsis3/`` with the S3 settings of the environment. ``LOCATION`` is a local path or an
``s3://`` URI for the JSON result. The block outlines come from the live PostGIS catalog,
``map_catalog_boundaries``, which only a Pod can reach. ``--blocks-geojson`` reads a
FeatureCollection with the same ``boundary_type`` and ``boundary_name`` properties instead.

The review reads one vegetation band (NIR, else Green, else band 2) and the validity mask at
``RES_M``, 0.1 m, from the coarsest COG overview that is still that fine. So its memory follows
the ground area of the map, not the pixel count of the COG. A 4.5 Gpx COG at 2.5 mm covers
2.8 ha, which is 2.8 million pixels at 0.1 m. A map over 150 ha is read coarser, so that it
stays at ``MAX_PIXELS``. 150 million pixels used 1.2 GB of a 2 GiB container. The review
measures the holes and the row direction of each block that the map captured, as
``orthophoto_quality_measures`` explains.

With the dataset, capture date, and modality of the map, the review looks up a reference map
for each captured block in the catalog, as ``orthophoto_quality_catalog`` explains. It reads
each block box of both maps at ``COREG_RES_M`` and co-registers them. The geometry of each
block records the reference it used and the review that qualified it, or ``no_reference``. It
also lists each closer map that it passed over, with the reason. ``--reference`` names one map
for every block instead, for a manual check.

Exit status: 0 when the review ran, with or without flags. 1 when a map or the outlines could
not be read. The result then holds ``status: error``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

from affine import Affine
import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.enums import Resampling  # type: ignore[import-untyped]
from rasterio.features import bounds as geometry_bounds, rasterize  # type: ignore[import-untyped]
from rasterio.warp import transform_geom  # type: ignore[import-untyped]
from rasterio.windows import from_bounds  # type: ignore[import-untyped]

from common.s3.uri import is_s3_uri, parse_s3_uri
from ingestion.catalog.live.postgis_reference import load_postgis_boundary_records
from ingestion.odm.direct.orthophoto_quality_catalog import CatalogMap, find_references
from ingestion.odm.direct.orthophoto_quality_measures import (
    HOLE_FLAG_M2,
    HOLE_MIN_M2,
    MAX_MISFIT_M,
    MAX_ROTATION_DEG,
    BoolArray,
    FloatArray,
    axial_stats,
    coregister,
    enclosed_holes,
    hole_grid,
    holes_by_block,
    row_directions,
)
from ingestion.spatial.spatial_kml import VINEYARD_BLOCK_BOUNDARY_TYPE
from ingestion.storage.report_artifacts import write_json_report

SCHEMA_VERSION = 1
# Block name -> {"map": CatalogMap | None, "qualified_by": str | None, "passed_over": [...]},
# for the captured blocks with a candidate, as ``choose_references`` returns them.
ReferenceLookup = Callable[[Sequence[str]], Mapping[str, Mapping[str, Any]]]
RES_M = 0.1
MAX_PIXELS = 150_000_000
MIN_BLOCK_TILES = 4
COREG_RES_M = 0.25
_GDAL_OPTIONS: dict[str, str | int] = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "VSI_CACHE": "TRUE",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_MULTIPLEX": "YES",
    "GDAL_CACHEMAX": 256,
    "GDAL_HTTP_TIMEOUT": 120,
    "GDAL_HTTP_MAX_RETRY": 4,
    "GDAL_HTTP_RETRY_DELAY": 10,
}


@dataclass(frozen=True)
class BlockOutline:
    """One vineyard block: its catalog name and its WGS84 GeoJSON polygon."""

    name: str
    geometry: Mapping[str, Any]


def block_outlines_from_records(records: Iterable[Mapping[str, Any]]) -> list[BlockOutline]:
    """Keep the vineyard blocks of typed boundary records, as PostGIS returns them.

    Raises:
        ValueError: If no record is a vineyard block.
    """

    outlines = [
        BlockOutline(str(record["boundary_name"]), record["geometry"])
        for record in records
        if record.get("boundary_type") == VINEYARD_BLOCK_BOUNDARY_TYPE
    ]
    if not outlines:
        raise ValueError("no vineyard block outlines")
    return outlines


def load_block_outlines(geojson: Path | None = None) -> list[BlockOutline]:
    """Read the block outlines from PostGIS, or from a FeatureCollection when one is given."""

    if geojson is None:
        return block_outlines_from_records(load_postgis_boundary_records())
    features = json.loads(geojson.read_text(encoding="utf-8"))["features"]
    return block_outlines_from_records(
        {**feature["properties"], "geometry": feature["geometry"]} for feature in features
    )


def gdal_source(source: str) -> str:
    """Return the path that GDAL opens for a local path, an HTTPS URL, or an S3 URI."""

    if is_s3_uri(source):
        bucket, key = parse_s3_uri(source)
        return f"/vsis3/{bucket}/{key}"
    return source


def gdal_options(environ: Mapping[str, str] = os.environ) -> dict[str, str | int]:
    """Return the GDAL settings, with the path-style S3 endpoint of ``S3_ENDPOINT_URL``."""

    options = dict(_GDAL_OPTIONS)
    endpoint = environ.get("S3_ENDPOINT_URL", "").strip()
    if endpoint:
        options["AWS_S3_ENDPOINT"] = endpoint.split("://", 1)[-1].rstrip("/")
        options["AWS_HTTPS"] = "YES" if endpoint.startswith("https://") else "NO"
        options["AWS_VIRTUAL_HOSTING"] = "FALSE"
    return options


def pick_bands(dataset: Any) -> tuple[int, str, int | None]:
    """Return the vegetation band number, its name, and the alpha band number or None."""

    names = [(name or "").lower() for name in dataset.descriptions]
    # ODM leaves the alpha band without a description, so the colour interpretation finds it.
    alpha = next(
        (
            index + 1
            for index, (name, color) in enumerate(zip(names, dataset.colorinterp))
            if name == "alpha" or color.name == "alpha"
        ),
        None,
    )
    for wanted in ("nir", "green"):
        if wanted in names:
            return names.index(wanted) + 1, wanted, alpha
    band = min(2, dataset.count)
    return band, f"band{band}", alpha


def _open_at(source: str, res_m: float) -> Any:
    """Open the coarsest overview of a raster that is still at least as fine as ``res_m``."""

    with rasterio.open(source) as full:
        band, _, _ = pick_bands(full)
        native = abs(full.transform.a)
        factors = full.overviews(band)
    level = max(
        (i for i, f in enumerate(factors) if native * f <= res_m * 1.001), default=None
    )
    return rasterio.open(source, **({} if level is None else {"overview_level": level}))


def _read_box(
    dataset: Any, box: Sequence[float], res_m: float
) -> tuple[FloatArray, BoolArray]:
    """Read the vegetation band and validity of a map over a box of its CRS at ``res_m``."""

    band, _, alpha = pick_bands(dataset)
    shape = (
        max(1, round((box[3] - box[1]) / res_m)),
        max(1, round((box[2] - box[0]) / res_m)),
    )
    window = {
        "window": from_bounds(*box, transform=dataset.transform),
        "out_shape": shape,
        "boundless": True,
    }
    average = {"resampling": Resampling.average, "fill_value": 0, "out_dtype": "float32"}
    values = dataset.read(band, **window, **average)
    if alpha:
        valid = dataset.read(alpha, **window, **average) > 127
    else:
        valid = dataset.read_masks(band, **window) > 0
    return values, valid & np.isfinite(values)


def _measure(source: str, outlines: Sequence[BlockOutline]) -> dict[str, Any]:
    """Return the holes, row directions, and grid facts of one map."""

    with rasterio.open(source) as full:
        band_no, band_name, alpha = pick_bands(full)
        native = abs(full.transform.a)
        width_m, height_m = full.width * native, full.height * abs(full.transform.e)
        full_transform, full_size, crs = full.transform, (full.width, full.height), full.crs
    res = max(RES_M, native, math.sqrt(width_m * height_m / MAX_PIXELS))
    shape = (max(1, int(height_m / res)), max(1, int(width_m / res)))
    average = {"out_shape": shape, "resampling": Resampling.average, "out_dtype": "float32"}
    # The maps are pixel-interleaved, so one read of the band and the alpha from the right
    # overview brings each block over the network once.
    with _open_at(source, res) as dataset:
        if alpha:
            valid = dataset.read(alpha, **average) > 127
        else:
            valid = dataset.read_masks(band_no, out_shape=shape) > 0
        band = dataset.read(band_no, **average)
    valid &= np.isfinite(band)
    transform = full_transform @ Affine.scale(full_size[0] / shape[1], full_size[1] / shape[0])
    # A sparse sample of the valid pixels gives the fill without a copy of the whole band.
    sample = band[::4, ::4][valid[::4, ::4]]
    band[~valid] = float(np.median(sample)) if sample.size else 0.0
    projected = [transform_geom("EPSG:4326", crs, outline.geometry) for outline in outlines]
    labelled = [(geometry, label) for label, geometry in enumerate(projected, start=1)]
    dtype = "uint8" if len(outlines) < 255 else "uint16"
    labels = rasterize(labelled, out_shape=shape, transform=transform, fill=0, dtype=dtype)
    directions = row_directions(band, valid, labels, res)
    del band, labels
    valid_cells, step = hole_grid(valid, res)
    valid_share = float(valid.mean())
    del valid
    cell_m2 = (res * step) ** 2
    hole_labels = enclosed_holes(valid_cells, cell_m2)
    cells_transform = transform @ Affine.scale(step)
    block_cells = rasterize(
        labelled, out_shape=hole_labels.shape, transform=cells_transform, fill=0, dtype="int32"
    )
    # A block counts when the map captured part of it: a valid cell or a hole cell.
    seen = np.bincount(
        block_cells[valid_cells | (hole_labels > 0)], minlength=len(labelled) + 1
    )
    present = [int(label) for label in np.flatnonzero(seen) if label]
    return {
        "band": band_name,
        "res_m": round(res, 3),
        "size_m": [round(width_m, 1), round(height_m, 1)],
        "crs": crs.to_string(),
        "valid_share": round(valid_share, 4),
        "present": present,
        "holes": holes_by_block(hole_labels, block_cells, cell_m2, len(outlines)),
        "directions": directions,
        "boxes": {label: geometry_bounds(projected[label - 1]) for label in present},
    }


def _geometry(candidate: Any, reference: Any, box: Sequence[float]) -> dict[str, Any]:
    """Return the co-registration of one block box against the reference map."""

    if reference.crs != candidate.crs:
        return {"status": "reference_crs_differs"}
    reviewed, reviewed_valid = _read_box(candidate, box, COREG_RES_M)
    known, known_valid = _read_box(reference, box, COREG_RES_M)
    fit = coregister(known, known_valid, reviewed, reviewed_valid, COREG_RES_M)
    if fit is None:
        return {"status": "too_few_windows"}
    return {"status": "measured", **asdict(fit), "flagged": fit.flagged}


def _geometries(
    orthophoto: str,
    measured: Mapping[str, Any],
    outlines: Sequence[BlockOutline],
    references: ReferenceLookup,
) -> dict[int, dict[str, Any]]:
    """Co-register each captured block that has a reference, and record that reference."""

    names = {label: outlines[label - 1].name for label in measured["present"]}
    chosen = references(sorted(set(names.values())))
    geometry: dict[int, dict[str, Any]] = {}
    if not chosen:
        return geometry
    opened: dict[str, Any] = {}
    try:
        candidate = _open_at(gdal_source(orthophoto), COREG_RES_M)
        opened[orthophoto] = candidate
        for label, name in names.items():
            if name not in chosen:
                continue
            found: CatalogMap | None = chosen[name]["map"]
            passed_over = list(chosen[name].get("passed_over", ()))
            if found is None:
                geometry[label] = {"status": "no_reference", "passed_over": passed_over}
                continue
            if found.orthophoto not in opened:
                opened[found.orthophoto] = _open_at(gdal_source(found.orthophoto), COREG_RES_M)
            fit = _geometry(candidate, opened[found.orthophoto], measured["boxes"][label])
            geometry[label] = {**fit, "reference": asdict(found)}
            if chosen[name].get("qualified_by"):
                geometry[label]["qualified_by"] = chosen[name]["qualified_by"]
            if passed_over:
                geometry[label]["passed_over"] = passed_over
    finally:
        for dataset in opened.values():
            dataset.close()
    return geometry


def review_orthophoto(
    orthophoto: str,
    outlines: Sequence[BlockOutline],
    *,
    references: ReferenceLookup | None = None,
) -> dict[str, Any]:
    """Review one orthophoto, and compare each block with a reference map of that block.

    Args:
        orthophoto: Local path, HTTPS URL, or S3 URI of the reviewed map.
        outlines: Vineyard block outlines in WGS84.
        references: Optional lookup that gets the names of the captured blocks and returns
            the reference of each block that has one.

    Returns:
        The JSON result: grid facts, each block that the map captured, the holes outside every
        block, the flags, and ``status`` ``flagged`` or ``clean``.
    """

    with rasterio.Env(**gdal_options()):
        measured = _measure(gdal_source(orthophoto), outlines)
        geometry: dict[int, dict[str, Any]] = {}
        if references is not None and measured["present"]:
            geometry = _geometries(orthophoto, measured, outlines, references)
    blocks: dict[str, Any] = {}
    flags: list[dict[str, Any]] = []
    for label in measured["present"]:
        name = outlines[label - 1].name
        holes = measured["holes"][label]
        tiles = measured["directions"].get(label, [])
        fit = geometry.get(label, {"status": "no_reference"})
        blocks[name] = {
            "holes": asdict(holes),
            "rows": axial_stats(tiles) if len(tiles) >= MIN_BLOCK_TILES else None,
            "geometry": fit,
        }
        if holes.flagged:
            flags.append({"block": name, "kind": "hole", "largest_m2": holes.largest_m2})
        if fit.get("flagged"):
            flags.append(
                {
                    "block": name,
                    "kind": "geometry",
                    "rotation_deg": fit["rotation_deg"],
                    "misfit_m": fit["misfit_m"],
                }
            )
    return {
        "schema_version": SCHEMA_VERSION,
        "orthophoto": orthophoto,
        "policy": {
            "hole_min_m2": HOLE_MIN_M2,
            "hole_flag_m2": HOLE_FLAG_M2,
            "max_rotation_deg": MAX_ROTATION_DEG,
            "max_misfit_m": MAX_MISFIT_M,
            "row_direction": "diagnostic",
        },
        **{key: measured[key] for key in ("band", "res_m", "size_m", "crs", "valid_share")},
        "blocks": blocks,
        "outside_blocks": {"holes": asdict(measured["holes"][0])},
        "flags": flags,
        "status": "flagged" if flags else "clean",
    }


def _lookup(args: argparse.Namespace) -> ReferenceLookup | None:
    """Return the reference lookup of the command line, or None without one."""

    if args.reference:
        given = {"map": CatalogMap("", args.reference, "", ""), "qualified_by": "given"}
        return lambda names: dict.fromkeys(names, given)
    if args.dataset_id and args.capture_date and args.modality:
        reviewed = CatalogMap(
            args.dataset_id, args.orthophoto, args.capture_date, args.modality
        )
        return lambda names: find_references(names, reviewed)
    return None


def main(argv: Sequence[str] | None = None) -> int:
    """Review one map, write its JSON result, and print a one-line summary."""

    parser = argparse.ArgumentParser(description="Review one finished orthophoto.")
    parser.add_argument("--orthophoto", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--dataset-id")
    parser.add_argument("--capture-date")
    parser.add_argument("--modality")
    parser.add_argument("--reference")
    parser.add_argument("--blocks-geojson", type=Path)
    args = parser.parse_args(argv)
    try:
        outlines = load_block_outlines(args.blocks_geojson)
        result = review_orthophoto(args.orthophoto, outlines, references=_lookup(args))
        status = 0
    except Exception as error:  # The result must record any failed read.
        result = {
            "schema_version": SCHEMA_VERSION,
            "orthophoto": args.orthophoto,
            "status": "error",
            "error": f"{type(error).__name__}: {error}"[:500],
        }
        status = 1
    write_json_report(args.output, result)
    summary = {"status": result["status"], "flags": result.get("flags", [])}
    print(json.dumps({**summary, "output": args.output}, sort_keys=True))
    return status


__all__ = [
    "BlockOutline",
    "ReferenceLookup",
    "block_outlines_from_records",
    "gdal_options",
    "gdal_source",
    "load_block_outlines",
    "main",
    "review_orthophoto",
]


if __name__ == "__main__":
    sys.exit(main())
