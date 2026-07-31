"""Apply normalized coordinate evidence to GIS sensor-sheet rows.

This pure policy owner keeps CSV header normalization and row-level enrichment separate from
the authenticated source loading and file writes composed by ``enrich_sensor_sheet``.
"""

from __future__ import annotations

from typing import Any

from GIS.kmz.kml_text_helpers import clean_fix_value
from GIS.scripts.coordinate_parsing import format_coordinate_pair
from GIS.scripts.enrich_sensor_sheet_blocks import (
    infer_block_from_coords,
    nearest_block_for_field,
)
from GIS.scripts.enrich_sensor_sheet_inventory import inventory_base_name
from GIS.scripts.enrich_sensor_sheet_kmz import (
    format_kmz_points,
    match_kmz_points,
    se0x_parent_primary_point,
    select_fix_quality,
)
from GIS.scripts.text_normalization import normalize_text


COORDINATE_HEADERS = [
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "kmz coords",
    "Nearest block (thingsboard)",
    "Nearest block (kmz)",
]


def parse_float(value: Any) -> float | None:
    """Convert one scalar-like value to ``float`` when it is valid.

    Args:
        value: Integer, float, string, or arbitrary attribute value to normalize.

    Returns:
        The numeric value, or ``None`` when conversion is not possible.
    """
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def extract_thingsboard_coordinates(attributes: dict[str, Any]) -> str:
    """Format canonical ThingsBoard latitude and longitude attributes.

    Args:
        attributes: Device attributes returned by the shared ThingsBoard inventory loader.

    Returns:
        A canonical coordinate pair, or an empty string when either value is unavailable.
    """
    lat = parse_float(attributes.get("latitude"))
    lon = parse_float(attributes.get("longitude"))
    if lat is None or lon is None:
        return ""
    return format_coordinate_pair(lat=lat, lon=lon)


def ensure_fieldnames(fieldnames: list[str]) -> list[str]:
    """Return the sensor-sheet headers with enrichment-owned columns present.

    Args:
        fieldnames: Input CSV header order.

    Returns:
        A copied header list preserving unmanaged columns while adding fix and coordinate
        fields.
    """
    updated = list(fieldnames)
    if "Fix" not in updated:
        insert_after = "Slope" if "Slope" in updated else "Description"
        if insert_after in updated:
            updated.insert(updated.index(insert_after) + 1, "Fix")
        else:
            updated.append("Fix")
    for header in COORDINATE_HEADERS:
        if header not in updated:
            updated.append(header)
    return updated


def enrich_row(
    row: dict[str, str],
    *,
    thingsboard_by_name: dict[str, dict[str, str]],
    thingsboard_by_dev_eui: dict[str, dict[str, str]],
    kmz_placemarks: list[dict[str, Any]],
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> dict[str, str]:
    """Enrich one sensor-sheet row from inventory, ThingsBoard, KMZ, and block evidence.

    Args:
        row: Merged sensor-sheet row to refresh.
        thingsboard_by_name: Live device records keyed by display name.
        thingsboard_by_dev_eui: Live device records keyed by lowercase dev-eui.
        kmz_placemarks: Normalized point records loaded from the current KMZ source.
        block_polygons: Vineyard polygons keyed by normalized block name.
        block_bounds: Bounding boxes paired with ``block_polygons`` for nearest-block lookup.

    Returns:
        A copied row with coordinate provenance, fix quality, and inferred block values
        updated.

    Examples:
        >>> result = enrich_row(
        ...     {"Device Name": "Probe-1", "IDB Device Name": "Probe-1", "euid": ""},
        ...     thingsboard_by_name={},
        ...     thingsboard_by_dev_eui={},
        ...     kmz_placemarks=[],
        ...     block_polygons={},
        ...     block_bounds={},
        ... )
        >>> result["IDB Device Name"]
        'Probe-1'
    """
    inventory_name = normalize_text(row.get("IDB Device Name"))
    base_name = inventory_base_name(inventory_name)
    dev_eui = normalize_text(row.get("euid")).lower()

    thingsboard_entry = thingsboard_by_dev_eui.get(dev_eui) if dev_eui else None
    if thingsboard_entry is None:
        for candidate in (inventory_name, base_name, normalize_text(row.get("Device Name"))):
            if candidate and candidate in thingsboard_by_name:
                thingsboard_entry = thingsboard_by_name[candidate]
                break

    matched_kmz_points = match_kmz_points(row, placemarks=kmz_placemarks)
    matched_kmz_points = se0x_parent_primary_point(
        matched_kmz_points,
        device_name=normalize_text(row.get("Device Name")),
    )
    kmz_points = matched_kmz_points

    enriched = dict(row)
    enriched["IDB Device Name"] = inventory_name
    enriched["euid"] = dev_eui
    enriched["Thingsboard coords"] = ""
    if isinstance(thingsboard_entry, dict):
        enriched["Thingsboard coords"] = thingsboard_entry.get("thingsboard_coords", "")
    existing_fix = clean_fix_value(enriched.get("Fix"))
    enriched["Fix"] = existing_fix or select_fix_quality(
        matched_kmz_points,
        preferred_name=normalize_text(row.get("Device Name")),
    )
    enriched["kmz coords"] = format_kmz_points(
        kmz_points,
        canonical_name=inventory_name or base_name,
        gis_device_name=normalize_text(row.get("Device Name")),
    )
    if "Nearest block (thingsboard)" in enriched:
        enriched["Nearest block (thingsboard)"] = nearest_block_for_field(
            enriched,
            field="Thingsboard coords",
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )
    if "Nearest block (kmz)" in enriched:
        enriched["Nearest block (kmz)"] = nearest_block_for_field(
            enriched,
            field="kmz coords",
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )
    inferred_block = infer_block_from_coords(
        enriched,
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )
    if inferred_block:
        enriched["Block"] = inferred_block
    return enriched


__all__ = [
    "COORDINATE_HEADERS",
    "enrich_row",
    "ensure_fieldnames",
    "extract_thingsboard_coordinates",
    "parse_float",
]
