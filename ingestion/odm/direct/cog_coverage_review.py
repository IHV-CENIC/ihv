"""Measure valid COG pixels inside the product's current catalog boundary.

This is a coarse publication screen. It does not establish row geometry, band
alignment, or absolute position accuracy. A rerun is held to the map that it replaces,
measured with the same code on the same boundaries, because a set that maps part of its
block can never reach the floor. A rerun of a broken map, which this review cannot measure,
needs only some coverage of each boundary.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import math
import re
from typing import Any

from common.io.json_helpers import write_json_object_atomically
from ingestion.catalog.live.postgis_reference import load_postgis_boundary_records
from ingestion.spatial.spatial_boundary_labels import (
    canonical_block_id,
    canonical_route_boundary_id,
)
from ingestion.odm.area_names import survey_area_routes

_GRID_SIZE = 2048
# On December 23, 2026 we lowered the floor from 99% to 90%. A same-day product that
# combines partial sets, such as Cd on 2025-12-17 at about 93%, can then publish. A broken
# run still fails.
_MIN_VALID_FRACTION = 0.90
# A rerun passes when it covers each boundary at least as well as the map that it replaces,
# less this share of the old fraction, or when it reaches the floor. The share is relative,
# so a rerun of a set that maps 2.5% of its block still fails at half of that. On December
# 24, 2026 the grid of this review moved the fraction of the four real COGs of H5 2025-12-16
# _010 and Cd 2025-12-17 _015 by at most 0.2% across grids of 1024 to 3072 cells. The rest
# allows for shots that a rerun leaves out: the home-shot step leaves out up to 6 of the 107
# captures of H2 2025-08-28 _003, at the ends of the flight. Both reruns covered more than
# the maps that they replace: 0.280 against 0.200 of H5, and 0.0244 against 0.0218 of Cd.
_RERUN_TOLERANCE = 0.05
# A map that this review cannot measure is broken: the map of H4 2025-12-16 _007 had a 2.3 mm
# grid with no validity mask. On December 24, 2026 we decided that a rerun replaces such a map
# with any coverage of its blocks. A new map keeps the floor.
_BROKEN_MAP_REASONS = frozenset({"cog_validity_mask_missing", "cog_pixel_area_invalid"})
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


def review_cog_coverage(
    product: Mapping[str, Any], replaced_map: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Read public COG alpha coverage within every declared live boundary.

    Args:
        product: Planned orthomosaic product with its public COG URL.
        replaced_map: ``published_map`` of a rerun entry, with the public COG URL of the map
            that the rerun replaces. A survey product keeps its own rule.

    Returns:
        The policy, the targets, each measurement, and ``passed``, ``failed``, or
        ``unavailable`` with a reason. A rerun review also has ``replaced_map``, and each of
        its measurements has the old fraction and the fraction that the rerun needs.
    """

    uri = str(product.get("public_asset_uri") or "")
    candidates = _boundary_candidates(product)
    survey = (product.get("processing_metadata") or {}).get("survey_area")
    if survey:
        # A survey covers one Big route or a reviewed route group. A group has no single
        # route ID, so the route targets come from the published folder. The folder must
        # name the area of the survey record.
        area = "+".join(name for kind, name in candidates if kind == "ugcs_route_boundary")
        if (
            not isinstance(survey, Mapping)
            or not re.fullmatch(r"[0-9a-f]{64}", str(survey.get("version") or ""))
            or not survey_area_routes(area)
            or survey.get("route_boundary_id") != area
        ):
            return {"status": "failed", "reason": "cog_survey_identity_invalid"}
        fields = survey.get("eligible_fields")
        if (
            not isinstance(fields, list)
            or not fields
            or not all(isinstance(name, str) and name.strip() for name in fields)
        ):
            return {"status": "failed", "reason": "cog_survey_fields_missing"}
        candidates.extend(("vineyard_block", canonical_block_id(name)) for name in fields)
    result: dict[str, Any] = {
        "public_asset_uri": uri,
        "policy": {
            "grid_size": _GRID_SIZE,
            "fraction_method": "sampled_valid_pixel_area_over_boundary_polygon_area",
            "min_valid_fraction": _MIN_VALID_FRACTION,
            "rerun_tolerance": _RERUN_TOLERANCE,
            "broken_replaced_map_reasons": sorted(_BROKEN_MAP_REASONS),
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
    measured = _measure_cog(uri, ids, boundaries, survey=bool(survey))
    if "status" in measured:
        return {**result, **measured}
    result.update(measured)
    measurements = measured["measurements"]
    if survey:
        names = {str(record["boundary_id"]): record["boundary_name"] for record in records}
        field_ids = set(
            _boundary_ids([(t, n) for t, n in candidates if t == "vineyard_block"], records)
        )
        complete = [
            m
            for m in measurements
            if m["boundary_id"] in field_ids and m["valid_fraction"] >= _MIN_VALID_FRACTION
        ]
        result["complete_fields"] = [names[m["boundary_id"]] for m in complete]
        result["survey_coverage"] = (
            "complete"
            if all(
                m["valid_fraction"] >= _MIN_VALID_FRACTION
                for m in measurements
                if m["boundary_id"] not in field_ids
            )
            else "partial"
        )
        result["policy"]["survey_requirement"] = "at_least_one_declared_field_complete"
        if not complete:
            return {**result, "status": "failed", "reason": "cog_boundary_coverage_incomplete"}
        result["map_sample_point"] = complete[0]["sample_point"]
        return {**result, "status": "passed"}
    if replaced_map:
        _hold_to_replaced_map(result, replaced_map, ids, boundaries)
    short = [
        item
        for item in measurements
        if item["valid_fraction"] <= 0
        or item["valid_fraction"] < item.get("required_valid_fraction", _MIN_VALID_FRACTION)
    ]
    if short and result.get("replaced_map", {}).get("status") == "unavailable":
        return {**result, "status": "unavailable", "reason": "cog_replaced_map_read_error"}
    if short:
        return {**result, "status": "failed", "reason": "cog_boundary_coverage_incomplete"}
    return {**result, "status": "passed"}


def _measure_cog(
    uri: str,
    ids: list[str],
    boundaries: Mapping[str, Any],
    *,
    survey: bool,
) -> dict[str, Any]:
    """Measure the valid fraction of one COG in each boundary on the review grid.

    Args:
        uri: COG URL or path.
        ids: Live boundary IDs to measure, in target order.
        boundaries: WGS84 geometry by boundary ID.
        survey: Whether a boundary too small to sample counts as empty instead of failing.

    Returns:
        ``mask_source`` and ``measurements``, or a ``status`` and ``reason`` when the COG
        cannot be measured.
    """

    try:
        from affine import Affine
        import numpy as np
        import rasterio  # type: ignore[import-untyped]
        from rasterio.enums import ColorInterp, MaskFlags, Resampling  # type: ignore[import-untyped]
        from rasterio.features import rasterize  # type: ignore[import-untyped]
        from rasterio.warp import transform_geom, transform as transform_coordinates  # type: ignore[import-untyped]

        measurements: list[dict[str, Any]] = []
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
                        "status": "failed",
                        "reason": "cog_validity_mask_missing",
                    }
                transform = cog.transform @ Affine.scale(
                    cog.width / _GRID_SIZE, cog.height / _GRID_SIZE
                )
                pixel_area = abs(transform.a * transform.e - transform.b * transform.d)
                if not math.isfinite(pixel_area) or pixel_area <= 0:
                    return {"status": "failed", "reason": "cog_pixel_area_invalid"}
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
                        if survey:
                            measurements.append(
                                {
                                    "boundary_id": boundary_id,
                                    "boundary_equivalent_cells": boundary_cells,
                                    "valid_cells": 0,
                                    "valid_fraction": 0.0,
                                    "reason": "cog_boundary_sample_too_small",
                                }
                            )
                            continue
                        return {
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
                    if valid and valid / boundary_cells >= _MIN_VALID_FRACTION:
                        rows, columns = np.nonzero(inside & valid_pixels)
                        middle = len(rows) // 2
                        x, y = transform @ (
                            int(columns[middle]) + 0.5,
                            int(rows[middle]) + 0.5,
                        )
                        longitudes, latitudes = transform_coordinates(
                            cog.crs, "EPSG:4326", [x], [y]
                        )
                        measurements[-1]["sample_point"] = [longitudes[0], latitudes[0]]
    except (ImportError, OSError, ValueError, TypeError) as exc:
        return {
            "status": "unavailable",
            "reason": "cog_coverage_read_error",
            "error_type": type(exc).__name__,
        }
    return {"mask_source": mask_source, "measurements": measurements}


def _hold_to_replaced_map(
    result: dict[str, Any],
    replaced_map: Mapping[str, Any],
    ids: list[str],
    boundaries: Mapping[str, Any],
) -> None:
    """Measure the replaced map, and set the fraction that each boundary of the rerun needs.

    A boundary needs the floor, or the old fraction less the tolerance when that is lower. A
    boundary that the old map could not measure needs the floor, unless the old map is broken:
    then the rerun needs only some coverage of the boundary.
    """

    uri = str(replaced_map["public_asset_uri"])
    old = _measure_cog(uri, ids, boundaries, survey=False)
    result["replaced_map"] = {
        "dataset_id": replaced_map.get("dataset_id"),
        "public_asset_uri": uri,
        **old,
    }
    fractions = {
        item["boundary_id"]: float(item["valid_fraction"])
        for item in old.get("measurements", [])
    }
    broken = old.get("reason") in _BROKEN_MAP_REASONS
    for item in result["measurements"]:
        replaced = fractions.get(item["boundary_id"])
        item["replaced_valid_fraction"] = replaced
        if broken:
            item["required_valid_fraction"] = 0.0
        elif replaced is None:
            item["required_valid_fraction"] = _MIN_VALID_FRACTION
        else:
            item["required_valid_fraction"] = min(
                _MIN_VALID_FRACTION, replaced * (1 - _RERUN_TOLERANCE)
            )


def gate_cog_coverage(
    product: Mapping[str, Any],
    execution: dict[str, Any],
    report_directory: Path,
    dataset_id: str,
    *,
    replaced_map: Mapping[str, Any] | None = None,
) -> bool:
    """Persist measured coverage and block catalog registration unless it passes.

    Args:
        product: Planned orthomosaic product with its public COG URL.
        execution: Mutable execution record of the entry.
        report_directory: Root of the durable reports.
        dataset_id: Entry ID that names the report.
        replaced_map: ``published_map`` of a rerun entry, which the rerun is held to.

    Returns:
        Whether registration may go on. A failed review also fails the entry.
    """

    review = review_cog_coverage(product, replaced_map)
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
