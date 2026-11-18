"""Compose capture-footprint evidence into typed vineyard boundary-fit reports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.spatial.spatial_boundary_geometry import (
    boundary_match as _boundary_match,
    field_components as _field_components,
)
from ingestion.spatial.spatial_footprint_geometry import (
    build_convex_footprint_segments as _build_convex_footprint_segments,
    footprint_geojson as _footprint_geojson,
)
from ingestion.spatial.spatial_kml import (
    Coordinate,
    SpatialBoundaryPolygons,
    UGCS_ROUTE_BOUNDARY_TYPE,
    VINEYARD_BLOCK_BOUNDARY_TYPE,
)
from ingestion.spatial.spatial_points import valid_lon_lat_points

FIELD_ADJACENCY_TOLERANCE_M = 25.0
HIGH_IDENTITY_RATIO = 0.95
MEDIUM_IDENTITY_RATIO = 0.75


def build_boundary_fit_analysis(
    points: Sequence[Coordinate],
    boundaries: SpatialBoundaryPolygons,
) -> dict[str, Any] | None:
    """Return separately serialized block and UgCS containment evidence.

    Args:
        points: Ordered longitude/latitude samples from one capture.
        boundaries: Explicit physical-block and UgCS-route polygon categories.

    Returns:
        Version-four containment evidence, or ``None`` when no usable footprint can be built.
    """

    valid_points = valid_lon_lat_points(points)
    footprint_segments, point_filter = _build_convex_footprint_segments(
        valid_points,
        boundaries.vineyard_blocks,
        route_boundary_polygons=boundaries.ugcs_route_boundaries,
    )
    if not footprint_segments:
        return None

    field_matches = _category_matches(
        boundaries.vineyard_blocks,
        boundary_type=VINEYARD_BLOCK_BOUNDARY_TYPE,
        footprint_segments=footprint_segments,
        capture_points=valid_points,
    )
    route_matches = _category_matches(
        boundaries.ugcs_route_boundaries,
        boundary_type=UGCS_ROUTE_BOUNDARY_TYPE,
        footprint_segments=footprint_segments,
        capture_points=valid_points,
    )
    contained_fields = _matched_ids(
        field_matches,
        identity_field="block_id",
        contained=True,
    )
    contained_routes = _matched_ids(
        route_matches,
        identity_field="route_boundary_id",
        contained=True,
    )
    partial_fields = _matched_ids(
        field_matches,
        identity_field="block_id",
        contained=False,
    )
    partial_routes = _matched_ids(
        route_matches,
        identity_field="route_boundary_id",
        contained=False,
    )
    connected_fields = _field_components(
        contained_fields,
        boundaries.vineyard_blocks,
        tolerance_m=FIELD_ADJACENCY_TOLERANCE_M,
    )
    return {
        "schema_version": 4,
        "method": "gps_segmented_convex_hull_boundary_containment",
        "footprint": _footprint_geojson(footprint_segments),
        "footprint_input_point_count": len(valid_points),
        "footprint_point_count": int(point_filter["retained_point_count"]),
        "footprint_segment_count": len(footprint_segments),
        "footprint_vertex_count": sum(len(segment) for segment in footprint_segments),
        "point_filter": point_filter,
        "field_blocks": field_matches,
        "ugcs_route_boundaries": route_matches,
        "contained_field_blocks": contained_fields,
        "contained_route_boundaries": contained_routes,
        "partial_field_blocks": partial_fields,
        "partial_route_boundaries": partial_routes,
        "contained_field_block_components": connected_fields,
        "contained_field_blocks_connected": len(connected_fields) <= 1,
        "field_adjacency_tolerance_m": FIELD_ADJACENCY_TOLERANCE_M,
        "smallest_contained_field_block": _copy_match(
            _smallest_contained_match(field_matches)
        ),
        "smallest_contained_route_boundary": _copy_match(
            _smallest_contained_match(route_matches)
        ),
    }


def boundary_fit_best_match(
    analysis: Mapping[str, Any] | None,
    *,
    prefer_route: bool = False,
    preferred_block_id: str | None = None,
) -> dict[str, Any] | None:
    """Return best-fit evidence while retaining its explicit boundary category."""

    if not isinstance(analysis, Mapping):
        return None
    fields = _mapping_items(analysis.get("field_blocks"))
    routes = _mapping_items(analysis.get("ugcs_route_boundaries"))
    contained_fields = [item for item in fields if item.get("contained")]
    contained_routes = [item for item in routes if item.get("contained")]
    contained = [*contained_fields, *contained_routes]
    selected: Mapping[str, Any] | None = None
    preferred = next(
        (
            item
            for item in fields
            if str(item.get("block_id") or "") == str(preferred_block_id or "")
        ),
        None,
    )
    if preferred is not None and (preferred.get("contained") or not contained):
        selected = preferred
    if prefer_route:
        selected = selected or min(contained_routes, key=_match_rank, default=None)
    if selected is None:
        selected = min(contained, key=_match_rank, default=None)
    if selected is None:
        selected = max(
            [*fields, *routes],
            key=lambda item: (
                float(item.get("coverage_ratio") or 0.0),
                -float(item.get("area_m2") or 0.0),
                _match_id(item),
            ),
            default=None,
        )
    if selected is None:
        return None
    contained_match = bool(selected.get("contained"))
    identity = _match_identity(selected)
    identity_ratio = _identity_ratio(selected, analysis)
    return {
        **identity,
        "boundary_type": str(selected.get("boundary_type") or ""),
        "confidence": _identity_confidence(identity_ratio),
        "identity_confidence": _identity_confidence(identity_ratio),
        "identity_percent": round(identity_ratio * 100, 2),
        "identity_ratio": round(identity_ratio, 4),
        "coverage_completeness": "complete" if contained_match else "partial",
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


def _identity_ratio(
    selected: Mapping[str, Any],
    analysis: Mapping[str, Any],
) -> float:
    """Return the share of capture points inside the selected boundary."""

    point_count = int(analysis.get("footprint_input_point_count") or 0)
    if point_count <= 0:
        return 0.0
    return min(
        1.0,
        int(selected.get("capture_point_count_inside_boundary") or 0) / point_count,
    )


def _identity_confidence(identity_ratio: float) -> str:
    """Classify boundary identity independently from coverage completeness."""

    if identity_ratio >= HIGH_IDENTITY_RATIO:
        return "high"
    if identity_ratio >= MEDIUM_IDENTITY_RATIO:
        return "medium"
    return "low"


def field_block_match_by_id(
    analysis: Mapping[str, Any] | None,
    block_id: str,
) -> Mapping[str, Any] | None:
    """Return one physical-block match by its canonical block ID."""

    if not isinstance(analysis, Mapping):
        return None
    return next(
        (
            item
            for item in _mapping_items(analysis.get("field_blocks"))
            if str(item.get("block_id") or "") == block_id
        ),
        None,
    )


def _category_matches(
    polygons_by_id: Mapping[str, Sequence[Sequence[Coordinate]]],
    *,
    boundary_type: str,
    footprint_segments: Sequence[Sequence[Coordinate]],
    capture_points: Sequence[Coordinate],
) -> list[dict[str, Any]]:
    """Measure every polygon in one already typed boundary category."""

    return [
        match
        for boundary_id, polygons in sorted(polygons_by_id.items())
        if (
            match := _boundary_match(
                str(boundary_id),
                boundary_type,
                polygons,
                footprint_segments,
                capture_points,
            )
        )
        is not None
    ]


def _matched_ids(
    matches: Sequence[Mapping[str, Any]],
    *,
    identity_field: str,
    contained: bool,
) -> list[str]:
    """Return stable IDs matching one explicit category and containment state."""

    return sorted(
        str(item.get(identity_field) or "")
        for item in matches
        if bool(item.get("contained")) is contained
    )


def _smallest_contained_match(
    matches: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    """Return the smallest-area contained match within one category."""

    return min(
        (item for item in matches if item.get("contained")),
        key=_match_rank,
        default=None,
    )


def _match_rank(item: Mapping[str, Any]) -> tuple[float, str]:
    """Return deterministic area and typed-identity ranking."""

    return (float(item.get("area_m2") or 0.0), _match_id(item))


def _match_id(item: Mapping[str, Any]) -> str:
    """Return the category-specific identity from a match payload."""

    return str(item.get("block_id") or item.get("route_boundary_id") or "")


def _match_identity(item: Mapping[str, Any]) -> dict[str, str]:
    """Return only the category-specific ID field for a best-fit payload."""

    if item.get("route_boundary_id") is not None:
        return {"route_boundary_id": str(item.get("route_boundary_id") or "")}
    return {"block_id": str(item.get("block_id") or "")}


def _mapping_items(value: object) -> list[Mapping[str, Any]]:
    """Return mapping entries from a serialized match collection."""

    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _copy_match(match: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Copy an optional match for JSON payload ownership."""

    return dict(match) if match is not None else None


__all__ = [
    "FIELD_ADJACENCY_TOLERANCE_M",
    "HIGH_IDENTITY_RATIO",
    "MEDIUM_IDENTITY_RATIO",
    "boundary_fit_best_match",
    "build_boundary_fit_analysis",
    "field_block_match_by_id",
]
