"""Build reviewed scan footprints and measure their intersection with a boundary.

An area estimate needs an explicit scan selection for each telemetry file. A raw
flight track can include transit and landing, so its convex hull is not a safe
coverage estimate. Selection ranges use zero-based indexes of valid GPS samples
in the source sidecar and are tied to its SHA-256 digest.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from hashlib import sha256
import json
import re
from typing import Any

from ingestion.spatial.spatial_footprint_geometry import (
    build_convex_footprint_segments,
    footprint_geojson,
)
from ingestion.spatial.spatial_kml import BlockPolygons, Coordinate
from ingestion.intake.unsorted_intake_sidecar_gps import parse_sidecar_gps_points_text

_PITCH_RE = re.compile(r"\bgb_pitch:\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)


def pitch_scan_ranges(text: str, pitch_bands: Sequence[Sequence[float]]) -> list[list[int]]:
    """Find contiguous SRT GPS samples whose gimbal pitch is in a reviewed band.

    The index counts valid GPS samples, not subtitle lines. A sidecar without GPS
    samples returns no ranges. Pitch is only one selection criterion; a return
    flight can keep the same pitch as the scan.
    """

    bands = _pitch_bands(pitch_bands)
    kept: list[int] = []
    index = 0
    for line in text.splitlines():
        points = parse_sidecar_gps_points_text(line, ".srt")
        if not points:
            continue
        if len(points) != 1:
            raise ValueError("SRT GPS line must contain exactly one point")
        pitch = _PITCH_RE.search(line)
        if pitch and any(low <= float(pitch.group(1)) <= high for low, high in bands):
            kept.append(index)
        index += 1
    if index != len(parse_sidecar_gps_points_text(text, ".srt")):
        raise ValueError("SRT GPS samples cannot be aligned to subtitle lines")
    return _ranges(kept)


def reviewed_scan_footprint(
    content: bytes,
    extension: str,
    selection: Mapping[str, Any],
    *,
    block_polygons: BlockPolygons | None = None,
    route_boundary_polygons: BlockPolygons | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Build separate hulls for reviewed scan ranges of one immutable sidecar.

    ``retained_ranges`` is required even with a pitch band so reviewers can
    bound transit that uses the scan pitch. A pitch band further restricts those
    ranges. The report retains both reviewed and actual ranges, and all excluded
    indexes, including empty sidecars.
    """

    digest = sha256(content).hexdigest()
    if digest != selection.get("sha256"):
        raise ValueError("sidecar SHA-256 differs from reviewed scan selection")
    text = content.decode("utf-8", errors="replace")
    points = parse_sidecar_gps_points_text(text, extension)
    if len(points) != selection.get("point_count"):
        raise ValueError("sidecar GPS count differs from reviewed scan selection")
    reviewed = _validated_ranges(selection.get("retained_ranges"), len(points))
    pitch_bands = selection.get("pitch_bands")
    if pitch_bands is not None:
        if extension.lower() != ".srt":
            raise ValueError("pitch bands require an SRT sidecar")
        pitch_ranges = pitch_scan_ranges(text, pitch_bands)
    else:
        pitch_ranges = [[0, len(points) - 1]] if points else []
    selected_indexes = sorted(set(_indexes(reviewed)).intersection(_indexes(pitch_ranges)))
    actual_ranges = _ranges(selected_indexes)
    footprints: list[list[Coordinate]] = []
    filters: list[dict[str, Any]] = []
    for start, end in actual_ranges:
        if end - start + 1 < 3:
            continue
        polygons, point_filter = build_convex_footprint_segments(
            points[start : end + 1],
            block_polygons,
            route_boundary_polygons=route_boundary_polygons,
        )
        footprints.extend(polygons)
        filters.append({"start_index": start, "end_index": end, "filter": point_filter})
    reviewed_indexes = _indexes(reviewed)
    selected_set = set(selected_indexes)
    excluded_ranges: list[dict[str, Any]] = []
    for index in range(len(points)):
        if index in selected_set:
            continue
        reason = (
            "outside_reviewed_scan_range"
            if index not in reviewed_indexes
            else "outside_reviewed_pitch_band"
        )
        if (
            excluded_ranges
            and excluded_ranges[-1]["end_index"] == index - 1
            and excluded_ranges[-1]["reason"] == reason
        ):
            excluded_ranges[-1]["end_index"] = index
            excluded_ranges[-1]["point_count"] += 1
        else:
            excluded_ranges.append(
                {
                    "start_index": index,
                    "end_index": index,
                    "point_count": 1,
                    "reason": reason,
                }
            )
    diagnostics = {
        "method": "reviewed_scan_segments",
        "sha256": digest,
        "input_point_count": len(points),
        "retained_point_count": len(selected_indexes),
        "reviewed_ranges": reviewed,
        "retained_ranges": actual_ranges,
        "excluded_ranges": excluded_ranges,
        "point_filters": filters,
    }
    return (footprint_geojson(footprints) if footprints else None), diagnostics


def measure_footprint_area(
    cursor: Any,
    footprints: Sequence[Mapping[str, Any]],
    boundaries: Sequence[Mapping[str, Any]],
) -> dict[str, float] | None:
    """Measure a same-boundary footprint union in PostGIS UTM zone 10.

    Empty footprint evidence stays unknown. PostGIS repairs input polygons,
    unions overlaps once, and measures the intersection in square metres.
    """

    if not footprints or not boundaries:
        return None
    footprint_collection = json.dumps(
        {"type": "GeometryCollection", "geometries": list(footprints)}
    )
    boundary_collection = json.dumps(
        {"type": "GeometryCollection", "geometries": list(boundaries)}
    )
    cursor.execute(
        """WITH areas AS (
            SELECT ST_UnaryUnion(ST_CollectionExtract(ST_MakeValid(
                ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s),4326),32610)),3))
                AS scan,
                   ST_UnaryUnion(ST_CollectionExtract(ST_MakeValid(
                ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s),4326),32610)),3))
                AS boundary
        ) SELECT ST_Area(boundary), ST_Area(ST_Intersection(scan,boundary)) FROM areas""",
        (footprint_collection, boundary_collection),
    )
    area, covered = cursor.fetchone()
    if not area or area <= 0:
        return None
    ratio = min(1.0, max(0.0, float(covered) / float(area)))
    return {
        "boundary_area_m2": float(area),
        "covered_area_m2": float(covered),
        "ratio": ratio,
    }


def _pitch_bands(value: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
    bands: list[tuple[float, float]] = []
    for band in value:
        if len(band) != 2 or float(band[0]) > float(band[1]):
            raise ValueError("invalid reviewed pitch band")
        bands.append((float(band[0]), float(band[1])))
    if not bands:
        raise ValueError("reviewed pitch bands cannot be empty")
    return bands


def _validated_ranges(value: object, count: int) -> list[list[int]]:
    if not isinstance(value, list):
        raise ValueError("reviewed retained_ranges are required")
    result: list[list[int]] = []
    previous_end = -1
    for item in value:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or any(type(number) is not int for number in item)
        ):
            raise ValueError("invalid reviewed scan range")
        start, end = item
        if start < 0 or start <= previous_end or end < start or end >= count:
            raise ValueError("reviewed scan ranges must be sorted and in bounds")
        result.append([start, end])
        previous_end = end
    return result


def _indexes(ranges: Sequence[Sequence[int]]) -> set[int]:
    return {index for start, end in ranges for index in range(start, end + 1)}


def _ranges(indexes: Sequence[int]) -> list[list[int]]:
    result: list[list[int]] = []
    for index in indexes:
        if result and index == result[-1][1] + 1:
            result[-1][1] = index
        else:
            result.append([index, index])
    return result
