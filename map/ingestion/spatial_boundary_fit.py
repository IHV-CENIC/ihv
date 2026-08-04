"""Compose capture-footprint evidence into vineyard boundary-fit reports.

Drone sorting is driven by the area enclosed by a set's GPS samples, not by the number of
samples that happen to land in each block. Footprint construction and polygon measurement live
in their direct geometry owners; this module retains report assembly and best-match policy.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.spatial_boundary_geometry import (
    boundary_match as _boundary_match,
    field_components as _field_components,
)
from map.ingestion.spatial_footprint_geometry import (
    build_convex_footprint_segments as _build_convex_footprint_segments,
    footprint_geojson as _footprint_geojson,
)
from map.ingestion.spatial_kml import BlockPolygons, Coordinate
from map.ingestion.spatial_points import valid_lon_lat_points

FIELD_ADJACENCY_TOLERANCE_M = 25.0


def build_boundary_fit_analysis(
    points: Sequence[Coordinate],
    block_polygons: BlockPolygons,
) -> dict[str, Any] | None:
    """Return containment evidence for boundaries covered by a GPS footprint.

    The capture footprint is the union of convex hulls from contiguous GPS segments after
    conservative endpoint filtering. Each candidate boundary is sampled deterministically at
    its vertices and edge midpoints. Keeping the covered sample indexes in the report lets the
    later report merge determine whether time-adjacent partial sets jointly cover the same
    boundary without loading KML again.

    Args:
        points: Ordered longitude/latitude samples from one capture.
        block_polygons: Field and route-boundary polygon rings keyed by stable label.

    Returns:
        JSON-compatible containment analysis, or ``None`` when no usable footprint can be
        constructed.
    """

    valid_points = valid_lon_lat_points(points)
    footprint_segments, point_filter = _build_convex_footprint_segments(
        valid_points,
        block_polygons,
    )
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
    connected_fields = _field_components(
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
        "contained_field_block_components": connected_fields,
        "contained_field_blocks_connected": len(connected_fields) <= 1,
        "field_adjacency_tolerance_m": FIELD_ADJACENCY_TOLERANCE_M,
        "smallest_contained_boundary": dict(smallest) if smallest else None,
    }


def boundary_fit_best_match(
    analysis: Mapping[str, Any] | None,
    *,
    prefer_route: bool = False,
    preferred_block_id: str | None = None,
) -> dict[str, Any] | None:
    """Return a best-fit payload compatible with existing report consumers.

    A caller may identify the field supported by a strict point majority when no boundary is
    fully contained. This avoids comparing partial-boundary ratios that use different sample
    denominators. Full containment still takes precedence unless ``preferred_block_id`` itself
    is contained.

    Args:
        analysis: Serialized boundary-fit analysis from ``build_boundary_fit_analysis``.
        prefer_route: Whether a contained route boundary should outrank contained fields.
        preferred_block_id: Optional point-policy winner to select when allowed by containment.

    Returns:
        Stable best-fit payload, or ``None`` when the analysis contains no boundary evidence.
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
    """Return one serialized boundary match by its stable block label.

    Args:
        analysis: Serialized boundary-fit analysis to inspect.
        block_id: Exact field or route-boundary label to select.

    Returns:
        The matching boundary evidence, or ``None`` when absent.
    """

    if not isinstance(analysis, Mapping):
        return None
    for item in analysis.get("boundaries") or []:
        if isinstance(item, Mapping) and str(item.get("block_id") or "") == block_id:
            return item
    return None


def _matched_ids(
    matches: Sequence[Mapping[str, Any]],
    *,
    kind: str,
    contained: bool,
) -> list[str]:
    """Return stable labels matching one boundary kind and containment state."""

    return sorted(
        str(item.get("block_id") or "")
        for item in matches
        if item.get("boundary_kind") == kind and bool(item.get("contained")) is contained
    )


def _smallest_contained_match(
    matches: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    """Return the smallest-area contained boundary using stable label tie-breaking."""

    return min(
        (item for item in matches if item.get("contained")),
        key=_match_rank,
        default=None,
    )


def _match_rank(item: Mapping[str, Any]) -> tuple[float, str]:
    """Return the deterministic area and label ranking key for a boundary match."""

    return (float(item.get("area_m2") or 0.0), str(item.get("block_id") or ""))


__all__ = [
    "FIELD_ADJACENCY_TOLERANCE_M",
    "boundary_fit_best_match",
    "boundary_match_by_id",
    "build_boundary_fit_analysis",
]
