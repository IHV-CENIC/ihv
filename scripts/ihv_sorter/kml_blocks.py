"""KML block polygon loading and spatial lookup helpers.

This module handles geometry lookup concerns for the sorter's block system:

- Point-in-polygon testing via a ray-casting algorithm.
- Mapping GPS points to named block polygons.

KML/KMZ polygon loading is shared with map ingestion through
``map.ingestion.spatial_kml.parse_kml_polygons``. Distance and nearest-block review helpers
live in ``ihv_sorter.kml_distance``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from map.ingestion.spatial_kml import parse_kml_polygons

UNKNOWN_BLOCK = "UNKNOWN"


@dataclass
class PointBlockHits:
    """Block-hit counts derived from evaluating GPS points against KML polygons.

    Attributes:
        block_counts: Per-block hit counts. Overlapping polygons can increment
            more than one block for the same point.
        point_blocks: One display label per matched point, plus the configured
            unmatched label for points that miss every polygon.
        unmatched_point_count: Number of points outside every loaded block polygon.
    """

    block_counts: Counter[str]
    point_blocks: list[str]
    unmatched_point_count: int


def polygon_bounds(
    polygon: list[tuple[float, float]],
) -> tuple[float, float, float, float]:
    """Compute a bounding box for one polygon.

    Args:
        polygon: A polygon expressed as ``(lon, lat)`` tuples.

    Returns:
        ``(min_lon, max_lon, min_lat, max_lat)`` for the polygon.
    """
    lons = [lon for lon, _ in polygon]
    lats = [lat for _, lat in polygon]
    return (min(lons), max(lons), min(lats), max(lats))


def build_block_bounds(
    block_polygons: dict[str, list[list[tuple[float, float]]]],
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Pre-compute bounds for each polygon in each block.

    Args:
        block_polygons: Block polygons keyed by block name.

    Returns:
        Bounds for each polygon grouped by block name.
    """
    return {
        block_id: [polygon_bounds(polygon) for polygon in polygons]
        for block_id, polygons in block_polygons.items()
    }


def point_in_polygon(lon: float, lat: float, polygon: list[tuple[float, float]]) -> bool:
    """Test whether a point lies inside a polygon.

    Args:
        lon: Point longitude.
        lat: Point latitude.
        polygon: Polygon expressed as ``(lon, lat)`` tuples.

    Returns:
        ``True`` when the point is inside the polygon.
    """
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) if (yj - yi) else 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def blocks_for_point(
    lon: float,
    lat: float,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
) -> list[str]:
    """Return every block that contains a point.

    Args:
        lon: Point longitude.
        lat: Point latitude.
        block_polygons: Block polygons keyed by block name.
        block_bounds: Optional pre-computed polygon bounds.

    Returns:
        Block names that contain the point in deterministic label order.
    """
    hits: list[str] = []
    for block_id, polygons in block_polygons.items():
        bounds_list = block_bounds.get(block_id, []) if block_bounds is not None else []
        for index, polygon in enumerate(polygons):
            if block_bounds is not None and index < len(bounds_list):
                min_lon, max_lon, min_lat, max_lat = bounds_list[index]
                if lon < min_lon or lon > max_lon or lat < min_lat or lat > max_lat:
                    continue
            if point_in_polygon(lon, lat, polygon):
                hits.append(block_id)
                break
    return ordered_block_hits(hits)


def ordered_block_hits(blocks: Sequence[str]) -> list[str]:
    """Return per-point block hits in deterministic display order.

    Args:
        blocks: Block labels matched by one GPS point.

    Returns:
        Block labels sorted alphabetically.
    """
    return sorted(blocks)


def count_point_block_hits(
    points: Sequence[tuple[float, float]],
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]] | None = None,
    *,
    unmatched_label: str | None = UNKNOWN_BLOCK,
    block_lookup: Callable[..., list[str]] = blocks_for_point,
) -> PointBlockHits:
    """Count block polygon hits for an ordered collection of GPS points.

    The helper keeps standalone sorter reports and map-ingestion assignment
    reports on the same point-in-polygon counting path. When a point intersects
    multiple blocks, every block count is incremented and the alphabetically
    first block becomes that point's display label.

    Args:
        points: Longitude/latitude points to classify.
        block_polygons: Block polygons keyed by block name.
        block_bounds: Optional pre-computed polygon bounds.
        unmatched_label: Optional display label to append for unmatched points.
        block_lookup: Point lookup function used for each GPS sample.

    Returns:
        Count summary for matched blocks and unmatched points.
    """
    block_counts: Counter[str] = Counter()
    point_blocks: list[str] = []
    unmatched_point_count = 0
    for lon, lat in points:
        hits = ordered_block_hits(
            block_lookup(
                lon,
                lat,
                block_polygons,
                block_bounds=block_bounds,
            )
        )
        if not hits:
            unmatched_point_count += 1
            if unmatched_label is not None:
                point_blocks.append(unmatched_label)
            continue
        point_blocks.append(hits[0])
        for block in hits:
            block_counts[block] += 1
    return PointBlockHits(
        block_counts=block_counts,
        point_blocks=point_blocks,
        unmatched_point_count=unmatched_point_count,
    )


def ranked_block_counts(
    block_counts: Mapping[str, int],
    *,
    excluded_blocks: frozenset[str] = frozenset(),
) -> list[tuple[str, int]]:
    """Return block hit counts in deterministic assignment priority order.

    Blocks with more GPS hits rank first; ties are broken by block label so
    sorter and map-ingestion reports choose the same winning block.

    Args:
        block_counts: Hit counts keyed by block label.
        excluded_blocks: Labels to omit before ranking, such as
            ``UNKNOWN_BLOCK``.

    Returns:
        ``(block, count)`` pairs sorted by descending hit count, then label.
    """
    return sorted(
        (
            (block, count)
            for block, count in block_counts.items()
            if block not in excluded_blocks
        ),
        key=lambda item: (-item[1], item[0]),
    )


def ordered_block_count_payload(block_counts: Mapping[str, int]) -> dict[str, int]:
    """Return block hit counts in stable label order for serialized reports.

    Args:
        block_counts: Hit counts keyed by block label.

    Returns:
        A ``dict`` ordered by block label for deterministic JSON payloads.
    """
    return dict(sorted(block_counts.items()))


__all__ = [
    "PointBlockHits",
    "UNKNOWN_BLOCK",
    "blocks_for_point",
    "build_block_bounds",
    "count_point_block_hits",
    "ordered_block_count_payload",
    "ordered_block_hits",
    "parse_kml_polygons",
    "point_in_polygon",
    "polygon_bounds",
    "ranked_block_counts",
]
