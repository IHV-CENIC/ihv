"""Shared geometry fixtures for split-candidate policy regressions."""

from __future__ import annotations

from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons


def boundaries(
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    *,
    route_boundary_polygons: dict[str, list[list[tuple[float, float]]]] | None = None,
) -> SpatialBoundaryPolygons:
    """Build boundaries from block polygons, with optional route boundaries."""

    return SpatialBoundaryPolygons(
        vineyard_blocks=block_polygons,
        ugcs_route_boundaries=route_boundary_polygons or {},
    )
