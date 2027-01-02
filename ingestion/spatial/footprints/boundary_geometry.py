"""Measure vineyard-boundary coverage and physical field adjacency.

This module owns the local planar geometry used after capture footprints have been built.
Report schema, best-match ranking, and assignment policy remain in their higher-level owners.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
import math
from typing import Any

from common.values.planar_polygon import (
    coordinate_bounds,
    point_in_polygon as _point_in_polygon,
    point_segment_distance as _point_segment_distance,
)
from ingestion.spatial.spatial_kml import (
    BlockPolygons,
    Coordinate,
    UGCS_ROUTE_BOUNDARY_TYPE,
)

_ON_EDGE_EPSILON = 1e-10


def boundary_match(
    boundary_id: str,
    boundary_type: str,
    polygons: Sequence[Sequence[Coordinate]],
    footprint_segments: Sequence[Sequence[Coordinate]],
    capture_points: Sequence[Coordinate],
) -> dict[str, Any] | None:
    """Measure how one named boundary overlaps a capture footprint.

    Args:
        boundary_id: Stable physical-block or UgCS-route label.
        boundary_type: Canonical category for ``boundary_id``.
        polygons: One or more polygon rings that form the named boundary.
        footprint_segments: Convex capture rings built from contiguous GPS segments.
        capture_points: Valid raw GPS samples retained for point-in-boundary evidence.

    Returns:
        JSON-compatible coverage evidence, or ``None`` when neither the footprint samples nor
        capture points overlap the boundary.
    """

    samples: list[Coordinate] = []
    area_m2 = 0.0
    rings = [_open_ring(polygon) for polygon in polygons]
    for ring in rings:
        if len(ring) < 3:
            continue
        samples.extend(_ring_samples(ring))
        area_m2 += abs(_projected_area_m2(ring))
    if not samples:
        return None
    footprints = [_contains_point(ring) for ring in footprint_segments if ring]
    boundaries = [_contains_point(ring) for ring in rings if ring]
    covered_indexes = [
        index for index, point in enumerate(samples) if any(test(point) for test in footprints)
    ]
    capture_points_inside = sum(
        any(test(point) for test in boundaries) for point in capture_points
    )
    if not covered_indexes and not capture_points_inside:
        return None
    coverage_ratio = len(covered_indexes) / len(samples)
    identity_field = (
        "route_boundary_id" if boundary_type == UGCS_ROUTE_BOUNDARY_TYPE else "block_id"
    )
    return {
        identity_field: boundary_id,
        "boundary_type": boundary_type,
        "area_m2": round(area_m2, 3),
        "sample_count": len(samples),
        "covered_sample_count": len(covered_indexes),
        "covered_sample_indexes": covered_indexes,
        "capture_point_count_inside_boundary": capture_points_inside,
        "coverage_ratio": round(coverage_ratio, 4),
        "coverage_percent": round(coverage_ratio * 100, 2),
        "contained": len(covered_indexes) == len(samples),
    }


def field_components(
    block_ids: Sequence[str],
    block_polygons: BlockPolygons,
    *,
    tolerance_m: float,
) -> list[list[str]]:
    """Group contained field IDs into physically adjacent components.

    Args:
        block_ids: Contained field labels to group.
        block_polygons: All available field and route-boundary polygons.
        tolerance_m: Maximum projected edge distance that counts as adjacent.

    Returns:
        Stable, sorted connected components of field labels.
    """

    remaining = set(block_ids)
    components: list[list[str]] = []
    while remaining:
        seed = min(remaining)
        remaining.remove(seed)
        component = {seed}
        pending = [seed]
        while pending:
            current = pending.pop()
            adjacent = {
                candidate
                for candidate in remaining
                if _boundaries_adjacent(
                    block_polygons.get(current, ()),
                    block_polygons.get(candidate, ()),
                    tolerance_m=tolerance_m,
                )
            }
            remaining.difference_update(adjacent)
            component.update(adjacent)
            pending.extend(sorted(adjacent))
        components.append(sorted(component))
    return sorted(components, key=lambda component: component[0])


def _open_ring(points: Sequence[Coordinate]) -> list[Coordinate]:
    """Normalize a polygon ring and remove its repeated closing vertex."""

    ring = [(float(lon), float(lat)) for lon, lat in points]
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    return ring


def _ring_samples(ring: Sequence[Coordinate]) -> list[Coordinate]:
    """Return every vertex and edge midpoint from an open polygon ring."""

    samples: list[Coordinate] = []
    for index, point in enumerate(ring):
        next_point = ring[(index + 1) % len(ring)]
        samples.extend(
            [
                point,
                ((point[0] + next_point[0]) / 2.0, (point[1] + next_point[1]) / 2.0),
            ]
        )
    return samples


def _contains_point(ring: Sequence[Coordinate]) -> Callable[[Coordinate], bool]:
    """Prepare a nonempty ring for repeated point tests, including its edge tolerance."""
    west, south, east, north = coordinate_bounds(ring)

    def contains(point: Coordinate) -> bool:
        """Skip ray casting only when the point lies beyond the expanded bounds."""
        x, y = point
        return (
            west - _ON_EDGE_EPSILON <= x <= east + _ON_EDGE_EPSILON
            and south - _ON_EDGE_EPSILON <= y <= north + _ON_EDGE_EPSILON
            and _point_in_or_on_polygon(point, ring)
        )

    return contains


def _point_in_or_on_polygon(point: Coordinate, polygon: Sequence[Coordinate]) -> bool:
    """Return whether a point is inside or numerically on a polygon edge."""

    if _point_in_polygon(point[0], point[1], polygon):
        return True
    return any(
        _point_segment_distance(*point, *start, *end) <= _ON_EDGE_EPSILON
        for start, end in _segments(polygon)
    )


def _projected_area_m2(ring: Sequence[Coordinate]) -> float:
    """Return the signed shoelace area after local metric projection."""

    projected = _project_points(ring)
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in _segments(projected)) / 2.0


def _project_points(points: Sequence[Coordinate]) -> list[Coordinate]:
    """Project vineyard-scale longitude/latitude points into local meters."""

    mean_latitude = sum(point[1] for point in points) / len(points)
    lon_scale = 111_320.0 * math.cos(math.radians(mean_latitude))
    return [(lon * lon_scale, lat * 110_540.0) for lon, lat in points]


def _boundaries_adjacent(
    first: Sequence[Sequence[Coordinate]],
    second: Sequence[Sequence[Coordinate]],
    *,
    tolerance_m: float,
) -> bool:
    """Return whether two multi-polygon boundaries touch, overlap, or are nearby."""

    for first_polygon in first:
        first_ring = _open_ring(first_polygon)
        for second_polygon in second:
            second_ring = _open_ring(second_polygon)
            if len(first_ring) < 3 or len(second_ring) < 3:
                continue
            if any(_point_in_or_on_polygon(point, second_ring) for point in first_ring):
                return True
            if any(_point_in_or_on_polygon(point, first_ring) for point in second_ring):
                return True
            if _ring_distance_m(first_ring, second_ring) <= tolerance_m:
                return True
    return False


def _ring_distance_m(first: Sequence[Coordinate], second: Sequence[Coordinate]) -> float:
    """Return the minimum projected point-to-edge distance between two rings."""

    combined = [*first, *second]
    projected = _project_points(combined)
    first_projected = projected[: len(first)]
    second_projected = projected[len(first) :]
    distances = [
        _point_segment_distance(point[0], point[1], start[0], start[1], end[0], end[1])
        for point in first_projected
        for start, end in _segments(second_projected)
    ]
    distances.extend(
        _point_segment_distance(point[0], point[1], start[0], start[1], end[0], end[1])
        for point in second_projected
        for start, end in _segments(first_projected)
    )
    return min(distances, default=math.inf)


def _segments(points: Sequence[Coordinate]) -> list[tuple[Coordinate, Coordinate]]:
    """Return closed-ring edge pairs for an open point sequence."""

    return [(point, points[(index + 1) % len(points)]) for index, point in enumerate(points)]


__all__ = ["boundary_match", "field_components"]
