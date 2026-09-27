"""Measure valid COG pixels inside the product's current catalog boundary.

This is a coarse publication screen. It does not establish row geometry, band
alignment, or absolute position accuracy.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import math
from typing import Any

from common.json_helpers import write_json_object_atomically
from ingestion.postgis_reference import load_postgis_boundary_records
from ingestion.spatial_boundary_labels import (
    canonical_block_id,
    canonical_route_boundary_id,
)

_GRID_SIZE = 2048
_MIN_VALID_FRACTION = 0.99
_MIN_BOUNDARY_CELLS = 1000


def _block_candidates(folder: str) -> list[tuple[str, str]]:
    """Resolve each block named by a single or grouped storage folder.

    Args:
        folder: One block alias or a plus-separated group of block aliases.

    Returns:
        A typed boundary candidate for each named block, in folder order.
    """

    return [("vineyard_block", canonical_block_id(part)) for part in folder.split("+")]


def _boundary_candidates(product: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Resolve the typed target names from the published path or explicit identity.

    Legacy UgCS plans place a route folder name in ``block_id``. The published
    path gives its actual boundary type and can name a joint route group.
    """

    prefix = str(product.get("ihv_storage_prefix") or "").strip("/")
    parts = prefix.split("/")
    if len(parts) >= 4 and parts[:2] == ["IHV", "PUBLISHED"]:
        if parts[2] == "UGCS":
            return [
                ("ugcs_route_boundary", canonical_route_boundary_id(alias))
                for alias in parts[3].split("+")
            ]
        if parts[2] == "BLOCKS":
            return _block_candidates(parts[3])
    route = str(product.get("route_boundary_id") or "").strip()
    block = str(product.get("block_id") or "").strip()
    candidates = []
    if route:
        candidates.append(("ugcs_route_boundary", canonical_route_boundary_id(route)))
    if block:
        candidates.extend(_block_candidates(block))
    return candidates


def _boundary_ids(
    candidates: list[tuple[str, str]], records: list[dict[str, Any]]
) -> list[str]:
    """Match route or block names to the live typed catalog IDs."""

    ids = []
    for boundary_type, name in candidates:
        matches = [
            str(record["boundary_id"])
            for record in records
            if record.get("boundary_type") == boundary_type
            and (
                str(record.get("boundary_id", "")).casefold() == name.casefold()
                or str(record.get("boundary_name", "")).casefold() == name.casefold()
            )
        ]
        if len(matches) != 1:
            return []
        if matches[0] not in ids:
            ids.append(matches[0])
    return ids


def _ring_area(ring: list[list[float]]) -> float:
    """Return planar ring area after shifting coordinates near the origin."""

    if len(ring) < 4:
        raise ValueError("boundary ring has too few points")
    x0, y0 = ring[0][:2]
    points = [(float(point[0]) - x0, float(point[1]) - y0) for point in ring]
    return (
        abs(
            sum(
                x1 * y2 - x2 * y1
                for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
            )
        )
        / 2
    )


def _polygon_area(geometry: Mapping[str, Any]) -> float:
    """Return the planar area of a projected Polygon or MultiPolygon."""

    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list):
        raise ValueError("boundary has no polygon coordinates")
    polygons: list[Any]
    if kind == "Polygon":
        polygons = [coordinates]
    elif kind == "MultiPolygon":
        polygons = coordinates
    else:
        raise ValueError("boundary must be a polygon")
    area = 0.0
    for rings in polygons:
        if not isinstance(rings, list) or not rings:
            raise ValueError("boundary polygon has no rings")
        area += _ring_area(rings[0]) - sum(_ring_area(ring) for ring in rings[1:])
    if not math.isfinite(area) or area <= 0:
        raise ValueError("boundary polygon area is invalid")
    return area


def review_cog_coverage(product: Mapping[str, Any]) -> dict[str, Any]:
    """Read public COG alpha coverage within every declared live boundary."""

    uri = str(product.get("public_asset_uri") or "")
    candidates = _boundary_candidates(product)
    result: dict[str, Any] = {
        "public_asset_uri": uri,
        "policy": {
            "grid_size": _GRID_SIZE,
            "fraction_method": "sampled_valid_pixel_area_over_boundary_polygon_area",
            "min_valid_fraction": _MIN_VALID_FRACTION,
            "min_boundary_cells": _MIN_BOUNDARY_CELLS,
        },
        "boundary_targets": [
            {"boundary_type": boundary_type, "boundary_name_or_id": name}
            for boundary_type, name in candidates
        ],
    }
    if not uri or not candidates:
        return {**result, "status": "failed", "reason": "cog_boundary_missing"}
    try:
        records = load_postgis_boundary_records()
    except Exception:
        return {**result, "status": "unavailable", "reason": "cog_boundary_read_error"}
    ids = _boundary_ids(candidates, records)
    if not ids:
        return {**result, "status": "failed", "reason": "cog_boundary_not_found"}
    result["boundary_ids"] = ids
    boundaries = {str(record["boundary_id"]): record["geometry"] for record in records}

    try:
        from affine import Affine
        import numpy as np
        import rasterio  # type: ignore[import-untyped]
        from rasterio.enums import ColorInterp, MaskFlags, Resampling  # type: ignore[import-untyped]
        from rasterio.features import rasterize  # type: ignore[import-untyped]
        from rasterio.warp import transform_geom  # type: ignore[import-untyped]

        measurements: list[dict[str, str | int | float]] = []
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            GDAL_HTTP_TIMEOUT="30",
            GDAL_HTTP_MAX_RETRY="1",
        ):
            with rasterio.open(uri) as cog:
                alpha_bands = [
                    index
                    for index, color in enumerate(cog.colorinterp, start=1)
                    if color == ColorInterp.alpha
                ]
                if len(alpha_bands) == 1:
                    mask_source = "alpha"
                    valid_pixels = (
                        cog.read(
                            alpha_bands[0],
                            out_shape=(_GRID_SIZE, _GRID_SIZE),
                            resampling=Resampling.average,
                        )
                        >= 128
                    )
                elif MaskFlags.per_dataset in cog.mask_flag_enums[0] or cog.nodata is not None:
                    mask_source = (
                        "internal_mask"
                        if MaskFlags.per_dataset in cog.mask_flag_enums[0]
                        else "nodata"
                    )
                    valid_pixels = (
                        cog.read_masks(
                            1,
                            out_shape=(_GRID_SIZE, _GRID_SIZE),
                            resampling=Resampling.average,
                        )
                        >= 128
                    )
                else:
                    return {
                        **result,
                        "status": "failed",
                        "reason": "cog_validity_mask_missing",
                    }
                transform = cog.transform @ Affine.scale(
                    cog.width / _GRID_SIZE, cog.height / _GRID_SIZE
                )
                pixel_area = abs(transform.a * transform.e - transform.b * transform.d)
                if not math.isfinite(pixel_area) or pixel_area <= 0:
                    return {**result, "status": "failed", "reason": "cog_pixel_area_invalid"}
                for boundary_id in ids:
                    geometry = transform_geom("EPSG:4326", cog.crs, boundaries[boundary_id])
                    boundary_area = _polygon_area(geometry)
                    boundary_cells = boundary_area / pixel_area
                    inside = rasterize(
                        [(geometry, 1)],
                        out_shape=(_GRID_SIZE, _GRID_SIZE),
                        transform=transform,
                        dtype="uint8",
                    ).astype(bool)
                    if boundary_cells < _MIN_BOUNDARY_CELLS:
                        return {
                            **result,
                            "status": "failed",
                            "reason": "cog_boundary_sample_too_small",
                            "boundary_id": boundary_id,
                            "boundary_equivalent_cells": boundary_cells,
                        }
                    valid = int(np.count_nonzero(inside & valid_pixels))
                    measurements.append(
                        {
                            "boundary_id": boundary_id,
                            "boundary_equivalent_cells": boundary_cells,
                            "valid_cells": valid,
                            "valid_fraction": min(1.0, valid / boundary_cells),
                        }
                    )
    except (ImportError, OSError, ValueError, TypeError) as exc:
        return {
            **result,
            "status": "unavailable",
            "reason": "cog_coverage_read_error",
            "error_type": type(exc).__name__,
        }
    result["mask_source"] = mask_source
    result["measurements"] = measurements
    if any(float(item["valid_fraction"]) < _MIN_VALID_FRACTION for item in measurements):
        return {**result, "status": "failed", "reason": "cog_boundary_coverage_incomplete"}
    return {**result, "status": "passed"}


def gate_cog_coverage(
    product: Mapping[str, Any],
    execution: dict[str, Any],
    report_directory: Path,
    dataset_id: str,
) -> bool:
    """Persist measured coverage and block catalog registration unless it passes."""

    review = review_cog_coverage(product)
    path = report_directory / "direct-odm-batch" / f"{dataset_id}-cog-coverage-review.json"
    write_json_object_atomically(path, review)
    execution.setdefault("report_paths", {})["cog_coverage_review"] = str(path)
    if review["status"] == "passed":
        execution.pop("reason", None)
        return True
    execution["reason"] = str(review["reason"])
    if review["status"] == "failed":
        execution["state"] = "failed"
    return False


__all__ = ["gate_cog_coverage", "review_cog_coverage"]
