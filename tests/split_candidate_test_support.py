"""Shared geometry fixtures for split-candidate policy regressions."""

from __future__ import annotations

from map.ingestion.spatial_kml import SpatialBoundaryPolygons


def split_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    """Return two separated block polygons that one capture can visit."""

    return {
        "H4": [
            [
                (-122.41, 38.49),
                (-122.39, 38.49),
                (-122.39, 38.51),
                (-122.41, 38.51),
            ]
        ],
        "H5": [
            [
                (-122.45, 38.49),
                (-122.43, 38.49),
                (-122.43, 38.51),
                (-122.45, 38.51),
            ]
        ],
    }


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
