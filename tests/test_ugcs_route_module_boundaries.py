"""Regression coverage for the focused UgCS route-geometry owner modules."""

from __future__ import annotations

from importlib.util import find_spec

from GIS.scripts import (
    ugcs_route_boundaries,
    ugcs_route_coverage,
    ugcs_route_points,
)


def test_ugcs_route_geometry_contracts_use_focused_direct_owners() -> None:
    """Keep coordinate, boundary, and coverage contracts out of one catch-all module."""

    assert find_spec("GIS.scripts.ugcs_route_geometry") is None
    assert ugcs_route_points.__all__ == [
        "COORDINATE_UNITS",
        "UgcsPoint",
        "closed_polygon_points",
        "coerce_route_point",
        "route_points_from_segments",
    ]
    assert ugcs_route_boundaries.__all__ == [
        "UgcsBoundaryPolygon",
        "UgcsRouteBoundaries",
        "extract_route_boundaries",
    ]
    assert ugcs_route_coverage.__all__ == ["route_blocks_covered"]
