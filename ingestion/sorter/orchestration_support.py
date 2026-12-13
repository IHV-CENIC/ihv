"""Load the vineyard block context used by sorter execution."""

from __future__ import annotations

from ingestion.catalog.live.postgis_reference import load_postgis_block_polygons
from ingestion.spatial.block_polygon_lookup import build_block_bounds


def load_block_context() -> tuple[
    dict[str, list[list[tuple[float, float]]]],
    dict[str, list[tuple[float, float, float, float]]],
    dict[str, int],
]:
    """Load current vineyard-block polygons, bounds, and ordering from PostGIS.

    The fixed typed PostGIS query excludes UgCS mission envelopes before this block-only
    context is built.
    """
    block_polygons = load_postgis_block_polygons()
    if not block_polygons:
        raise SystemExit("No usable vineyard-block polygons found in PostGIS")
    return (
        block_polygons,
        build_block_bounds(block_polygons),
        {block_name: idx for idx, block_name in enumerate(block_polygons)},
    )
