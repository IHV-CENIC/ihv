"""Coordinate parsing and block-lookup helpers for sensor-sheet enrichment."""

from __future__ import annotations

from GIS.scripts.coordinate_parsing import parse_canonical_lon_lat_pairs
from GIS.scripts.enrich_sensor_sheet_inventory import inventory_base_name
from GIS.scripts.text_normalization import normalize_text
from scripts.ihv_sorter.block_polygon_lookup import (
    blocks_for_point,
)
from scripts.ihv_sorter.kml_distance import nearest_block_across_points


def coordinate_points_from_row(row: dict[str, str]) -> list[tuple[float, float]]:
    """Collect all parsed coordinate pairs present in one sheet row."""
    coordinate_points: list[tuple[float, float]] = []
    for field in ("PostGIS coords",):
        coordinate_points.extend(parse_canonical_lon_lat_pairs(row.get(field)))
    return coordinate_points


def containing_block_hits(
    coordinate_points: list[tuple[float, float]],
    *,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> set[str]:
    """Return the set of vineyard blocks that contain any supplied coordinates."""
    if not coordinate_points:
        return set()

    block_hits: set[str] = set()
    for lon, lat in coordinate_points:
        block_hits.update(
            blocks_for_point(
                lon,
                lat,
                block_polygons,
                block_bounds,
            )
        )
    return block_hits


def is_direct_inventory_row(row: dict[str, str]) -> bool:
    """Return whether a sheet row already points directly at an inventory device name."""
    device_name = normalize_text(row.get("Device Name"))
    inventory_name = normalize_text(row.get("IDB Device Name"))
    if not device_name or not inventory_name:
        return False
    return device_name in {inventory_name, inventory_base_name(inventory_name)}


def infer_block_from_coords(
    row: dict[str, str],
    *,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> str:
    """Infer a missing block only when direct-inventory coordinates land in one block."""
    if normalize_text(row.get("Block")) or not is_direct_inventory_row(row):
        return ""

    block_hits = containing_block_hits(
        coordinate_points_from_row(row),
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )
    if len(block_hits) == 1:
        return next(iter(block_hits))
    return ""


def nearest_block_suggestion(
    row: dict[str, str],
    *,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> str:
    """Return a nearest-block suggestion using all coordinates present in a row."""
    coordinate_points = coordinate_points_from_row(row)
    return nearest_block_for_points(
        coordinate_points,
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )


def nearest_block_for_field(
    row: dict[str, str],
    *,
    field: str,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> str:
    """Return a nearest-block suggestion using coordinates from one specific field."""
    coordinate_points = parse_canonical_lon_lat_pairs(row.get(field))
    return nearest_block_for_points(
        coordinate_points,
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )


def nearest_block_for_points(
    coordinate_points: list[tuple[float, float]],
    *,
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> str:
    """Summarize the containing or nearest block for a set of coordinates."""
    if not coordinate_points:
        return ""

    block_hits = containing_block_hits(
        coordinate_points,
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )
    if len(block_hits) == 1:
        return f"{next(iter(block_hits))} (contains coords)"
    if len(block_hits) > 1:
        joined = ", ".join(sorted(block_hits))
        return f"{joined} (multiple containing coords)"

    nearest = nearest_block_across_points(coordinate_points, block_polygons)
    if nearest is None:
        return ""
    block_name, distance_m = nearest
    rounded_distance_m = int(round(distance_m))
    return f"{block_name} (nearest {rounded_distance_m} m)"
