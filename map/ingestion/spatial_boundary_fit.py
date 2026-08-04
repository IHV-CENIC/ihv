"""Match capture footprints against contained field and UgCS boundaries.

Drone sorting is driven by the area enclosed by a set's GPS samples, not by
the number of samples that happen to land in each block.  This module owns the
small planar geometry needed to build a convex capture footprint, measure
boundary containment, rank the smallest contained boundary, and describe
physical adjacency between contained field blocks.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from typing import Any

from GIS.kmz.kml_polygon_geometry import point_in_polygon, point_segment_distance
from map.ingestion.spatial_footprint_points import select_capture_footprint_segments
from map.ingestion.spatial_kml import BlockPolygons, Coordinate
from map.ingestion.spatial_points import valid_lon_lat_points
from map.ingestion.spatial_route_boundaries import boundary_kind

FIELD_ADJACENCY_TOLERANCE_M = 25.0
_ON_EDGE_EPSILON = 1e-10


def build_boundary_fit_analysis(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons,
) -> dict[str, Any] | None:
    """Return containment evidence for boundaries covered by a GPS footprint.

    The capture footprint is the union of convex hulls from contiguous GPS
    segments after conservative endpoint filtering.  Each candidate boundary
    is sampled deterministically at its vertices and edge midpoints.  Keeping
    the covered sample indexes in the report lets the later report merge
    determine whether time-adjacent partial sets jointly cover the same
    boundary without loading KML again.
    """

    valid_points = valid_lon_lat_points(points)
    point_segments, point_filter = select_capture_footprint_segments(
        valid_points,
        block_polygons,
    )
    footprint_segments = [
        footprint for segment in point_segments if len(footprint := _convex_hull(segment)) >= 3
    ]
    if not footprint_segments:
        return None

    matches = [
        match
        for block_id, polygons in sorted(block_polygons.items())
        if (
            match := _boundary_match(
                str(block_id),
                polygons,
                footprint_segments,
                valid_points,
            )
        )
        is not None
    ]
    contained_fields = _matched_ids(matches, kind="field_block", contained=True)
    contained_routes = _matched_ids(matches, kind="route_boundary", contained=True)
    partial_fields = _matched_ids(matches, kind="field_block", contained=False)
    field_components = _field_components(
        contained_fields,
        block_polygons,
        tolerance_m=FIELD_ADJACENCY_TOLERANCE_M,
    )
    smallest = _smallest_contained_match(matches)
    return {
        "schema_version": 2,
        "method": "gps_segmented_convex_hull_boundary_containment",
        "footprint": _footprint_geojson(footprint_segments),
        "footprint_input_point_count": len(valid_points),
        "footprint_point_count": int(point_filter["retained_point_count"]),
        "footprint_segment_count": len(footprint_segments),
        "footprint_vertex_count": sum(len(segment) for segment in footprint_segments),
        "point_filter": point_filter,
        "boundaries": matches,
        "contained_field_blocks": contained_fields,
        "contained_route_boundaries": contained_routes,
        "partial_field_blocks": partial_fields,
        "contained_field_block_components": field_components,
        "contained_field_blocks_connected": len(field_components) <= 1,
        "field_adjacency_tolerance_m": FIELD_ADJACENCY_TOLERANCE_M,
        "smallest_contained_boundary": dict(smallest) if smallest else None,
    }


def convex_footprint_polygon(
    points: Sequence[Coordinate],
) -> dict[str, Any] | None:
    """Return discontinuity-safe GeoJSON convex-hull footprint geometry."""

    point_segments, _ = select_capture_footprint_segments(points)
    footprint_segments = [
        footprint for segment in point_segments if len(footprint := _convex_hull(segment)) >= 3
    ]
    if not footprint_segments:
        return None
    return _footprint_geojson(footprint_segments)


def boundary_fit_best_match(
    analysis: Mapping[str, Any] | None,
    *,
    prefer_route: bool = False,
    preferred_block_id: str | None = None,
) -> dict[str, Any] | None:
    """Return a best-fit payload compatible with existing report consumers.

    A caller may identify the field supported by a strict point majority when
    no boundary is fully contained.  This avoids comparing partial-boundary
    ratios that use different sample denominators.  Full containment still
    takes precedence unless ``preferred_block_id`` itself is contained.
    """

    if not isinstance(analysis, Mapping):
        return None
    boundaries = [
        item for item in analysis.get("boundaries") or [] if isinstance(item, Mapping)
    ]
    contained = [item for item in boundaries if item.get("contained")]
    selected: Mapping[str, Any] | None = None
    preferred = next(
        (
            item
            for item in boundaries
            if str(item.get("block_id") or "") == str(preferred_block_id or "")
        ),
        None,
    )
    if preferred is not None and (preferred.get("contained") or not contained):
        selected = preferred
    if prefer_route:
        routes = [item for item in contained if item.get("boundary_kind") == "route_boundary"]
        selected = selected or min(routes, key=_match_rank, default=None)
    if selected is None:
        selected = min(contained, key=_match_rank, default=None)
    if selected is None:
        selected = max(
            boundaries,
            key=lambda item: (
                float(item.get("coverage_ratio") or 0.0),
                -float(item.get("area_m2") or 0.0),
                str(item.get("block_id") or ""),
            ),
            default=None,
        )
    if selected is None:
        return None
    contained_match = bool(selected.get("contained"))
    return {
        "block_id": str(selected.get("block_id") or ""),
        "boundary_kind": str(selected.get("boundary_kind") or ""),
        "confidence": "high" if contained_match else "low",
        "coverage_percent": round(float(selected.get("coverage_ratio") or 0.0) * 100, 2),
        "coverage_ratio": float(selected.get("coverage_ratio") or 0.0),
        "method": (
            "smallest_contained_boundary" if contained_match else "partial_boundary_coverage"
        ),
        "point_count": int(analysis.get("footprint_point_count") or 0),
        "reasons": [
            (
                "smallest boundary contained by GPS footprint"
                if contained_match
                else "GPS footprint only partially covers candidate boundary"
            )
        ],
    }


def boundary_match_by_id(
    analysis: Mapping[str, Any] | None,
    block_id: str,
) -> Mapping[str, Any] | None:
    """Return one serialized boundary match by its stable block label."""

    if not isinstance(analysis, Mapping):
        return None
    for item in analysis.get("boundaries") or []:
        if isinstance(item, Mapping) and str(item.get("block_id") or "") == block_id:
            return item
    return None


def _boundary_match(
    block_id: str,
    polygons: Sequence[Sequence[Coordinate]],
    footprint_segments: Sequence[Sequence[Coordinate]],
    capture_points: Sequence[Coordinate],
) -> dict[str, Any] | None:
    samples: list[Coordinate] = []
    area_m2 = 0.0
    for polygon in polygons:
        ring = _open_ring(polygon)
        if len(ring) < 3:
            continue
        samples.extend(_ring_samples(ring))
        area_m2 += abs(_projected_area_m2(ring))
    if not samples:
        return None
    covered_indexes = [
        index
        for index, point in enumerate(samples)
        if any(_point_in_or_on_polygon(point, footprint) for footprint in footprint_segments)
    ]
    capture_points_inside = sum(
        any(_point_in_or_on_polygon(point, _open_ring(polygon)) for polygon in polygons)
        for point in capture_points
    )
    if not covered_indexes and not capture_points_inside:
        return None
    coverage_ratio = len(covered_indexes) / len(samples)
    return {
        "block_id": block_id,
        "boundary_kind": boundary_kind(block_id),
        "area_m2": round(area_m2, 3),
        "sample_count": len(samples),
        "covered_sample_count": len(covered_indexes),
        "covered_sample_indexes": covered_indexes,
        "capture_point_count_inside_boundary": capture_points_inside,
        "coverage_ratio": round(coverage_ratio, 4),
        "coverage_percent": round(coverage_ratio * 100, 2),
        "contained": len(covered_indexes) == len(samples),
    }


def _footprint_geojson(footprints: Sequence[Sequence[Coordinate]]) -> dict[str, Any]:
    rings = [[list(point) for point in [*footprint, footprint[0]]] for footprint in footprints]
    if len(rings) == 1:
        return {"type": "Polygon", "coordinates": [rings[0]]}
    return {
        "type": "MultiPolygon",
        "coordinates": [[ring] for ring in rings],
    }


def _convex_hull(points: Sequence[Coordinate]) -> list[Coordinate]:
    unique = sorted(set(points))
    if len(unique) < 3:
        return unique

    def cross(origin: Coordinate, first: Coordinate, second: Coordinate) -> float:
        return (first[0] - origin[0]) * (second[1] - origin[1]) - (first[1] - origin[1]) * (
            second[0] - origin[0]
        )

    lower: list[Coordinate] = []
    for point in unique:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    upper: list[Coordinate] = []
    for point in reversed(unique):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return [*lower[:-1], *upper[:-1]]


def _open_ring(points: Sequence[Coordinate]) -> list[Coordinate]:
    ring = [(float(lon), float(lat)) for lon, lat in points]
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    return ring


def _ring_samples(ring: Sequence[Coordinate]) -> list[Coordinate]:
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


def _point_in_or_on_polygon(point: Coordinate, polygon: Sequence[Coordinate]) -> bool:
    ring = list(polygon)
    if point_in_polygon(point[0], point[1], ring):
        return True
    return any(
        point_segment_distance(
            point[0],
            point[1],
            start[0],
            start[1],
            end[0],
            end[1],
        )
        <= _ON_EDGE_EPSILON
        for start, end in _segments(ring)
    )


def _projected_area_m2(ring: Sequence[Coordinate]) -> float:
    projected = _project_points(ring)
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in _segments(projected)) / 2.0


def _project_points(points: Sequence[Coordinate]) -> list[Coordinate]:
    mean_latitude = sum(point[1] for point in points) / len(points)
    lon_scale = 111_320.0 * math.cos(math.radians(mean_latitude))
    return [(lon * lon_scale, lat * 110_540.0) for lon, lat in points]


def _field_components(
    block_ids: Sequence[str],
    block_polygons: BlockPolygons,
    *,
    tolerance_m: float,
) -> list[list[str]]:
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


def _boundaries_adjacent(
    first: Sequence[Sequence[Coordinate]],
    second: Sequence[Sequence[Coordinate]],
    *,
    tolerance_m: float,
) -> bool:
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
    combined = [*first, *second]
    projected = _project_points(combined)
    first_projected = projected[: len(first)]
    second_projected = projected[len(first) :]
    distances = [
        point_segment_distance(point[0], point[1], start[0], start[1], end[0], end[1])
        for point in first_projected
        for start, end in _segments(second_projected)
    ]
    distances.extend(
        point_segment_distance(point[0], point[1], start[0], start[1], end[0], end[1])
        for point in second_projected
        for start, end in _segments(first_projected)
    )
    return min(distances, default=math.inf)


def _segments(points: Sequence[Coordinate]) -> list[tuple[Coordinate, Coordinate]]:
    return [(point, points[(index + 1) % len(points)]) for index, point in enumerate(points)]


def _matched_ids(
    matches: Sequence[Mapping[str, Any]],
    *,
    kind: str,
    contained: bool,
) -> list[str]:
    return sorted(
        str(item.get("block_id") or "")
        for item in matches
        if item.get("boundary_kind") == kind and bool(item.get("contained")) is contained
    )


def _smallest_contained_match(
    matches: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    return min(
        (item for item in matches if item.get("contained")),
        key=_match_rank,
        default=None,
    )


def _match_rank(item: Mapping[str, Any]) -> tuple[float, str]:
    return (float(item.get("area_m2") or 0.0), str(item.get("block_id") or ""))


__all__ = [
    "FIELD_ADJACENCY_TOLERANCE_M",
    "boundary_fit_best_match",
    "boundary_match_by_id",
    "build_boundary_fit_analysis",
    "convex_footprint_polygon",
]
