"""Summarize and rank named-block hits for sorter and ingestion reports."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from scripts.ihv_sorter.block_polygon_lookup import blocks_for_point as _blocks_for_point

UNKNOWN_BLOCK = "UNKNOWN"


@dataclass
class PointBlockHits:
    """Block-hit counts derived from evaluating GPS points against polygons.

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


def count_point_block_hits(
    points: Sequence[tuple[float, float]],
    block_polygons: Mapping[str, Sequence[Sequence[tuple[float, float]]]],
    block_bounds: Mapping[str, Sequence[tuple[float, float, float, float]]] | None = None,
    *,
    unmatched_label: str | None = UNKNOWN_BLOCK,
    block_lookup: Callable[..., list[str]] = _blocks_for_point,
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
        hits = sorted(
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
    "count_point_block_hits",
    "ordered_block_count_payload",
    "ranked_block_counts",
]
