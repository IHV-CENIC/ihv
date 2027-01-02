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
from itertools import pairwise
from typing import Any

from common.values.planar_polygon import point_in_polygon
from ingestion.spatial.assignment.outliers import TAKEOFF_LANDING_OUTLIER_BLOCKS
from ingestion.spatial.spatial_kml import (
    BlockPolygons,
    Coordinate,
    UGCS_ROUTE_BOUNDARY_TYPE,
    VINEYARD_BLOCK_BOUNDARY_TYPE,
)
from ingestion.spatial.spatial_points import valid_lon_lat_points
from common.values.geographic_distance import haversine_distance as _haversine_distance

FOOTPRINT_DISCONTINUITY_MIN_M = 100.0
FOOTPRINT_DISCONTINUITY_MEDIAN_MULTIPLIER = 8.0
FOOTPRINT_DISCONTINUITY_MIN_POINT_COUNT = 8
FOOTPRINT_ENDPOINT_MAX_POINT_COUNT = 5
FOOTPRINT_MIN_POLYGON_POINT_COUNT = 3

_IndexedPoint = tuple[int, Coordinate]


def select_capture_footprint_segments(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons | None = None,
    *,
    route_boundary_polygons: BlockPolygons | None = None,
) -> tuple[list[list[Coordinate]], dict[str, Any]]:
    """Return discontinuity-safe point segments and filtering diagnostics.

    Raw WGS-84-valid samples remain the source of point-in-block counts.  For
    footprint geometry, short detached endpoint segments are removed when they
    introduce no unique typed field or route-boundary evidence.  Longer
    disconnected segments remain separate, preventing an artificial
    convex-hull bridge while preserving real multi-flight or multi-boundary
    evidence.  Up to five contiguous H2/H4/I endpoint samples are also removed
    when another field is represented by the capture run.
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
        route_boundary_polygons,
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
    """Drop leading and trailing points that only touch the takeoff and landing area.

    A flight starts and ends at the home point, so those points describe the transit
    rather than the surveyed ground. A track with too few points to form a polygon is
    left alone, because trimming it further would leave no footprint at all.

    Args:
        indexed: Track points with their original positions.
        block_polygons: Vineyard block polygons, or None when none are loaded.
        excluded_reasons: Exclusion reasons keyed by original index, updated in place.

    Returns:
        The retained points, in track order.
    """

    if not block_polygons or len(indexed) <= FOOTPRINT_MIN_POLYGON_POINT_COUNT:
        return indexed
    start = 0
    while start < min(FOOTPRINT_ENDPOINT_MAX_POINT_COUNT, len(indexed)):
        if not _home_only(_polygon_hits(indexed[start][1], block_polygons)):
            break
        start += 1
    end = len(indexed)
    while end > max(start, len(indexed) - FOOTPRINT_ENDPOINT_MAX_POINT_COUNT):
        if not _home_only(_polygon_hits(indexed[end - 1][1], block_polygons)):
            break
        end -= 1
    if (start == 0 and end == len(indexed)) or end - start < FOOTPRINT_MIN_POLYGON_POINT_COUNT:
        return indexed
    # A home-only track has no separate survey area.
    if not any(
        _polygon_hits(point, block_polygons) - TAKEOFF_LANDING_OUTLIER_BLOCKS
        for _, point in indexed
    ):
        return indexed
    for index, _ in indexed[:start]:
        excluded_reasons[index] = "home_block_endpoint"
    for index, _ in indexed[end:]:
        excluded_reasons[index] = "home_block_endpoint"
    return indexed[start:end]


def _sequence_discontinuities(
    indexed: Sequence[_IndexedPoint],
) -> tuple[float, float, list[dict[str, Any]]]:
    """Find the gaps in a track that are too large to be continuous flight.

    Consecutive captures are metres apart, so a much larger step means the aircraft
    transited between areas and the two sides belong to separate footprints.

    Args:
        indexed: Track points with their original positions.

    Returns:
        The median and the threshold distance, plus one record per discontinuity.
    """

    distances = [
        _haversine_distance(
            first[1][1],
            first[1][0],
            second[1][1],
            second[1][0],
            unit="m",
        )
        for first, second in pairwise(indexed)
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
    """Cut the track into continuous segments at the reported discontinuities.

    Args:
        indexed: Track points with their original positions.
        discontinuities: Gap records naming the point each cut follows.

    Returns:
        The segments, in track order.
    """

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
    route_boundary_polygons: BlockPolygons | None,
    *,
    excluded_reasons: dict[int, str],
) -> list[list[_IndexedPoint]]:
    """Drop short leading and trailing segments that are incidental to the survey.

    Only the ends are trimmed, and only while more than one segment remains, so a
    survey never loses its middle or its last segment.

    Args:
        segments: Continuous track segments, in order.
        block_polygons: Vineyard block polygons, or None when none are loaded.
        route_boundary_polygons: Route boundary polygons, or None when none are loaded.
        excluded_reasons: Exclusion reasons keyed by original index, updated in place.

    Returns:
        The retained segments, in order.
    """

    retained = list(segments)
    removed_at_start = 0
    while len(retained) > 1:
        candidate = retained[0]
        remaining = retained[1:]
        if removed_at_start + len(candidate) > FOOTPRINT_ENDPOINT_MAX_POINT_COUNT:
            break
        if not _short_endpoint_is_incidental(
            candidate,
            remaining,
            block_polygons,
            route_boundary_polygons,
        ):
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
        if not _short_endpoint_is_incidental(
            candidate,
            remaining,
            block_polygons,
            route_boundary_polygons,
        ):
            break
        removed_at_end += len(candidate)
        _exclude_segment(candidate, excluded_reasons)
        retained.pop()
    return retained


def _short_endpoint_is_incidental(
    candidate: Sequence[_IndexedPoint],
    remaining: Sequence[Sequence[_IndexedPoint]],
    block_polygons: BlockPolygons | None,
    route_boundary_polygons: BlockPolygons | None,
) -> bool:
    """Decide whether one end segment is transit rather than surveyed ground.

    A segment is incidental only when it is short, when enough points remain to still
    form a footprint, and when it adds no block or route coverage the rest of the
    track does not already have.

    Args:
        candidate: The end segment under consideration.
        remaining: Every other retained segment.
        block_polygons: Vineyard block polygons, or None when none are loaded.
        route_boundary_polygons: Route boundary polygons, or None when none are loaded.

    Returns:
        True when the segment can be dropped.
    """

    if not candidate or len(candidate) > FOOTPRINT_ENDPOINT_MAX_POINT_COUNT:
        return False
    if sum(len(segment) for segment in remaining) < FOOTPRINT_MIN_POLYGON_POINT_COUNT:
        return False
    if not block_polygons and not route_boundary_polygons:
        return True
    candidate_hits = _segment_boundary_hits(
        candidate,
        block_polygons,
        route_boundary_polygons,
    )
    remaining_hits = {
        boundary
        for segment in remaining
        for boundary in _segment_boundary_hits(
            segment,
            block_polygons,
            route_boundary_polygons,
        )
    }
    unique_hits = candidate_hits.difference(remaining_hits)
    return not unique_hits or all(
        boundary_type == VINEYARD_BLOCK_BOUNDARY_TYPE
        and boundary_id in TAKEOFF_LANDING_OUTLIER_BLOCKS
        for boundary_type, boundary_id in unique_hits
    )


def _segment_boundary_hits(
    segment: Sequence[_IndexedPoint],
    block_polygons: BlockPolygons | None,
    route_boundary_polygons: BlockPolygons | None,
) -> set[tuple[str, str]]:
    """Return typed boundary identities intersected by one GPS segment."""

    hits: set[tuple[str, str]] = set()
    for _, point in segment:
        hits.update(
            (VINEYARD_BLOCK_BOUNDARY_TYPE, block_id)
            for block_id in _polygon_hits(point, block_polygons)
        )
        hits.update(
            (UGCS_ROUTE_BOUNDARY_TYPE, route_boundary_id)
            for route_boundary_id in _polygon_hits(point, route_boundary_polygons)
        )
    return hits


def _polygon_hits(
    point: Coordinate,
    polygons_by_id: BlockPolygons | None,
) -> set[str]:
    """Return normalized polygon IDs containing one point."""

    if not polygons_by_id:
        return set()
    lon, lat = point
    return {
        str(boundary_id).strip().upper()
        for boundary_id, polygons in polygons_by_id.items()
        if any(point_in_polygon(lon, lat, polygon) for polygon in polygons)
    }


def _home_only(block_ids: set[str]) -> bool:
    """Report whether a point set touches only the takeoff and landing blocks."""

    return bool(block_ids) and block_ids.issubset(TAKEOFF_LANDING_OUTLIER_BLOCKS)


def _exclude_segment(
    segment: Sequence[_IndexedPoint],
    excluded_reasons: dict[int, str],
) -> None:
    """Mark every point of one segment as an excluded short endpoint."""

    for index, _ in segment:
        excluded_reasons[index] = "short_disconnected_endpoint_segment"


def _excluded_ranges(excluded_reasons: Mapping[int, str]) -> list[dict[str, Any]]:
    """Collapse the excluded point indexes into contiguous ranges per reason.

    Reporting ranges rather than individual indexes keeps the footprint report readable
    when a long transit is excluded.

    Args:
        excluded_reasons: Exclusion reason keyed by original point index.

    Returns:
        One record per contiguous run, with its reason and point count.
    """

    ranges: list[dict[str, Any]] = []
    for index in sorted(excluded_reasons):
        reason = excluded_reasons[index]
        if ranges and ranges[-1]["reason"] == reason and ranges[-1]["end_index"] == index - 1:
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
