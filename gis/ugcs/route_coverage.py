"""Derive block-coverage evidence from normalized UgCS route coordinates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ingestion.spatial.spatial_kml import BlockPolygons


def route_blocks_covered(
    points: Sequence[tuple[float, float]],
    block_polygons: BlockPolygons | None,
) -> str:
    """Return route block labels from point-in-polygon evidence.

    Args:
        points: Route points in ``(lon, lat)`` order.
        block_polygons: Optional block polygon map used by spatial assignment.

    Returns:
        A semicolon-separated list of intersected block labels, or an empty string when no
        route points or block polygons are available.
    """

    if not points or not block_polygons:
        return ""
    from ingestion.spatial.assignment.block_assignment import assign_points_to_block
    from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons

    assignment = assign_points_to_block(
        points,
        SpatialBoundaryPolygons.vineyard_only(block_polygons),
    )
    counts = assignment.get("block_counts")
    if not isinstance(counts, Mapping):
        return ""
    return "; ".join(str(name) for name in counts if name)


__all__ = ["route_blocks_covered"]
