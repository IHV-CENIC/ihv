"""Prepare ordered GPS samples for capture-footprint construction.

Drone sidecars commonly include a few launch or landing samples before or after
the dense capture run.  A single distant endpoint can stretch one convex hull
across blocks that the camera never covered.  This module keeps those raw
samples available to point-count reporting while selecting the contiguous
segments that are safe to use as footprint polygons.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from statistics import median
from typing import Any

from GIS.kmz.kml_polygon_geometry import point_in_polygon
from map.ingestion.spatial_assignment_outliers import TAKEOFF_LANDING_OUTLIER_BLOCKS
from map.ingestion.spatial_kml import BlockPolygons, Coordinate
from map.ingestion.spatial_points import valid_lon_lat_points
from map.ingestion.spatial_route_boundaries import is_route_boundary
from scripts.ihv_sorter.kml_distance import haversine_dist_m

FOOTPRINT_DISCONTINUITY_MIN_M = 100.0
FOOTPRINT_DISCONTINUITY_MEDIAN_MULTIPLIER = 8.0
FOOTPRINT_DISCONTINUITY_MIN_POINT_COUNT = 8
FOOTPRINT_ENDPOINT_MAX_POINT_COUNT = 5
FOOTPRINT_MIN_POLYGON_POINT_COUNT = 3

_IndexedPoint = tuple[int, Coordinate]


def select_capture_footprint_segments(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons | None = None,
) -> tuple[list[list[Coordinate]], dict[str, Any]]:
    """Return discontinuity-safe point segments and filtering diagnostics.

    Raw WGS-84-valid samples remain the source of point-in-block counts.  For
    footprint geometry, short detached endpoint segments are removed when they
    introduce no unique non-home field evidence.  Longer disconnected segments
    remain separate, preventing an artificial convex-hull bridge while
    preserving real multi-flight or multi-block evidence.  Up to five
    contiguous H2/H4/I endpoint samples are also removed when another field is
    represented by the capture run.
    """

    valid_points = valid_lon_lat_points(points)
    indexed: list[_IndexedPoint] = list(enumerate(valid_points))
    excluded_reasons: dict[int, str] = {}

    indexed = _trim_home_endpoints(
        indexed,
        block_polygons,
        excluded_reasons=excluded_reasons,
    )
    median_step_m, threshold_m, discontinuities = _sequence_discontinuities(indexed)
    segments = _split_segments(indexed, discontinuities)
    segments = _trim_short_endpoint_segments(
        segments,
        block_polygons,
        excluded_reasons=excluded_reasons,
    )

    coordinate_segments = [[point for _, point in segment] for segment in segments]
    retained_count = sum(len(segment) for segment in segments)
    diagnostics: dict[str, Any] = {
        "method": "discontinuity_segments_with_home_endpoint_trim",
        "input_point_count": len(valid_points),
        "retained_point_count": retained_count,
        "excluded_point_count": len(excluded_reasons),
        "segment_count": len(segments),
        "median_step_distance_m": round(median_step_m, 3),
        "discontinuity_threshold_m": round(threshold_m, 3),
        "discontinuities": discontinuities,
        "excluded_ranges": _excluded_ranges(excluded_reasons),
    }
    return coordinate_segments, diagnostics


def _trim_home_endpoints(
    indexed: list[_IndexedPoint],
    block_polygons: BlockPolygons | None,
    *,
    excluded_reasons: dict[int, str],
) -> list[_IndexedPoint]:
    if not block_polygons or len(indexed) <= FOOTPRINT_MIN_POLYGON_POINT_COUNT:
        return indexed
    hits = {index: _field_hits(point, block_polygons) for index, point in indexed}
    if not any(
        block_ids.difference(TAKEOFF_LANDING_OUTLIER_BLOCKS)
        for block_ids in hits.values()
    ):
        return indexed

    start = 0
    while start < min(FOOTPRINT_ENDPOINT_MAX_POINT_COUNT, len(indexed)):
        index, _ = indexed[start]
        if not _home_only(hits[index]):
            break
        start += 1
    end = len(indexed)
    while end > max(start, len(indexed) - FOOTPRINT_ENDPOINT_MAX_POINT_COUNT):
        index, _ = indexed[end - 1]
        if not _home_only(hits[index]):
            break
        end -= 1
    if end - start < FOOTPRINT_MIN_POLYGON_POINT_COUNT:
        return indexed
    for index, _ in indexed[:start]:
        excluded_reasons[index] = "home_block_endpoint"
    for index, _ in indexed[end:]:
        excluded_reasons[index] = "home_block_endpoint"
    return indexed[start:end]


def _sequence_discontinuities(
    indexed: Sequence[_IndexedPoint],
) -> tuple[float, float, list[dict[str, Any]]]:
    distances = [
        haversine_dist_m(first[1][0], first[1][1], second[1][0], second[1][1])
        for first, second in zip(indexed, indexed[1:])
    ]
    positive_distances = [distance for distance in distances if distance > 0.0]
    median_step_m = float(median(positive_distances)) if positive_distances else 0.0
    threshold_m = max(
        FOOTPRINT_DISCONTINUITY_MIN_M,
        median_step_m * FOOTPRINT_DISCONTINUITY_MEDIAN_MULTIPLIER,
    )
    if len(indexed) < FOOTPRINT_DISCONTINUITY_MIN_POINT_COUNT:
        return median_step_m, threshold_m, []
    discontinuities = [
        {
            "before_index": indexed[offset][0],
            "after_index": indexed[offset + 1][0],
            "distance_m": round(distance, 3),
        }
        for offset, distance in enumerate(distances)
        if distance > threshold_m
    ]
    return median_step_m, threshold_m, discontinuities


def _split_segments(
    indexed: list[_IndexedPoint],
    discontinuities: Sequence[Mapping[str, Any]],
) -> list[list[_IndexedPoint]]:
    if not indexed:
        return []
    split_after = {int(item["before_index"]) for item in discontinuities}
    segments: list[list[_IndexedPoint]] = []
    current: list[_IndexedPoint] = []
    for item in indexed:
        current.append(item)
        if item[0] in split_after:
            segments.append(current)
            current = []
    if current:
        segments.append(current)
    return segments


def _trim_short_endpoint_segments(
    segments: list[list[_IndexedPoint]],
    block_polygons: BlockPolygons | None,
    *,
    excluded_reasons: dict[int, str],
) -> list[list[_IndexedPoint]]:
    retained = list(segments)
    removed_at_start = 0
    while len(retained) > 1:
        candidate = retained[0]
        remaining = retained[1:]
        if removed_at_start + len(candidate) > FOOTPRINT_ENDPOINT_MAX_POINT_COUNT:
            break
        if not _short_endpoint_is_incidental(candidate, remaining, block_polygons):
            break
        removed_at_start += len(candidate)
        _exclude_segment(candidate, excluded_reasons)
        retained.pop(0)

    removed_at_end = 0
    while len(retained) > 1:
        candidate = retained[-1]
        remaining = retained[:-1]
        if removed_at_end + len(candidate) > FOOTPRINT_ENDPOINT_MAX_POINT_COUNT:
            break
        if not _short_endpoint_is_incidental(candidate, remaining, block_polygons):
            break
        removed_at_end += len(candidate)
        _exclude_segment(candidate, excluded_reasons)
        retained.pop()
    return retained


def _short_endpoint_is_incidental(
    candidate: Sequence[_IndexedPoint],
    remaining: Sequence[Sequence[_IndexedPoint]],
    block_polygons: BlockPolygons | None,
) -> bool:
    if not candidate or len(candidate) > FOOTPRINT_ENDPOINT_MAX_POINT_COUNT:
        return False
    if sum(len(segment) for segment in remaining) < FOOTPRINT_MIN_POLYGON_POINT_COUNT:
        return False
    if not block_polygons:
        return True
    candidate_hits = _segment_field_hits(candidate, block_polygons)
    remaining_hits = {
        block_id
        for segment in remaining
        for block_id in _segment_field_hits(segment, block_polygons)
    }
    unique_hits = candidate_hits.difference(remaining_hits)
    return not unique_hits or unique_hits.issubset(TAKEOFF_LANDING_OUTLIER_BLOCKS)


def _segment_field_hits(
    segment: Sequence[_IndexedPoint],
    block_polygons: BlockPolygons,
) -> set[str]:
    return {
        block_id
        for _, point in segment
        for block_id in _field_hits(point, block_polygons)
    }


def _field_hits(point: Coordinate, block_polygons: BlockPolygons) -> set[str]:
    lon, lat = point
    return {
        str(block_id).strip().upper()
        for block_id, polygons in block_polygons.items()
        if not is_route_boundary(str(block_id))
        and any(point_in_polygon(lon, lat, polygon) for polygon in polygons)
    }


def _home_only(block_ids: set[str]) -> bool:
    return bool(block_ids) and block_ids.issubset(TAKEOFF_LANDING_OUTLIER_BLOCKS)


def _exclude_segment(
    segment: Sequence[_IndexedPoint],
    excluded_reasons: dict[int, str],
) -> None:
    for index, _ in segment:
        excluded_reasons[index] = "short_disconnected_endpoint_segment"


def _excluded_ranges(excluded_reasons: Mapping[int, str]) -> list[dict[str, Any]]:
    ranges: list[dict[str, Any]] = []
    for index in sorted(excluded_reasons):
        reason = excluded_reasons[index]
        if (
            ranges
            and ranges[-1]["reason"] == reason
            and ranges[-1]["end_index"] == index - 1
        ):
            ranges[-1]["end_index"] = index
            ranges[-1]["point_count"] += 1
            continue
        ranges.append(
            {
                "start_index": index,
                "end_index": index,
                "point_count": 1,
                "reason": reason,
            }
        )
    return ranges


__all__ = [
    "FOOTPRINT_DISCONTINUITY_MEDIAN_MULTIPLIER",
    "FOOTPRINT_DISCONTINUITY_MIN_M",
    "FOOTPRINT_ENDPOINT_MAX_POINT_COUNT",
    "select_capture_footprint_segments",
]
