"""Apply normalized coordinate evidence to GIS sensor-sheet rows.

This pure policy owner keeps CSV header normalization and row-level enrichment separate from
the authenticated source loading and file writes composed by ``enrich_sensor_sheet``.
"""

from __future__ import annotations

from typing import Any

from GIS.scripts.coordinate_parsing import format_coordinate_pair, format_decimal
from GIS.scripts.enrich_sensor_sheet_blocks import (
    infer_block_from_coords,
    nearest_block_for_field,
)
from GIS.scripts.enrich_sensor_sheet_inventory import inventory_base_name
from GIS.scripts.text_normalization import clean_fix_value, normalize_text


ENRICHMENT_HEADERS = [
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "PostGIS coords",
    "Altitude ASL (m, NAVD88)",
    "Firmware version",
    "Nearest block (thingsboard)",
    "Nearest block (postgis)",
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
    for header in ENRICHMENT_HEADERS:
        if header not in updated:
            updated.append(header)
    return updated


def enrich_row(
    row: dict[str, str],
    *,
    thingsboard_by_name: dict[str, dict[str, str]],
    thingsboard_by_dev_eui: dict[str, dict[str, str]],
    postgis_by_name: dict[str, dict[str, Any]],
    postgis_by_dev_eui: dict[str, dict[str, Any]],
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    block_bounds: dict[str, list[tuple[float, float, float, float]]],
) -> dict[str, str]:
    """Enrich one sensor-sheet row from inventory, ThingsBoard, and PostGIS evidence.

    Args:
        row: Merged sensor-sheet row to refresh.
        thingsboard_by_name: Live device records keyed by display name.
        thingsboard_by_dev_eui: Live device records keyed by lowercase dev-eui.
        postgis_by_name: Canonical PostGIS sensor records keyed by sensor name.
        postgis_by_dev_eui: Canonical PostGIS sensor records keyed by lowercase dev-eui.
        block_polygons: Vineyard polygons keyed by normalized block name.
        block_bounds: Bounding boxes paired with ``block_polygons`` for nearest-block lookup.

    Returns:
        A copied row with coordinate provenance, altitude, firmware, fix quality, and block
        values updated.

    Examples:
        >>> result = enrich_row(
        ...     {"Device Name": "Probe-1", "IDB Device Name": "Probe-1", "euid": ""},
        ...     thingsboard_by_name={},
        ...     thingsboard_by_dev_eui={},
        ...     postgis_by_name={},
        ...     postgis_by_dev_eui={},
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

    device_name_value = normalize_text(row.get("Device Name"))
    postgis_entry = postgis_by_name.get(device_name_value)
    if postgis_entry is None and dev_eui:
        postgis_entry = postgis_by_dev_eui.get(dev_eui)

    enriched = dict(row)
    enriched["IDB Device Name"] = inventory_name
    enriched["euid"] = dev_eui
    enriched["Thingsboard coords"] = ""
    enriched["Firmware version"] = "unknown"
    if isinstance(thingsboard_entry, dict):
        enriched["Thingsboard coords"] = thingsboard_entry.get("thingsboard_coords", "")
        enriched["Firmware version"] = thingsboard_entry.get("firmware_version", "unknown")
    enriched["Fix"] = clean_fix_value(enriched.get("Fix"))
    enriched["PostGIS coords"] = ""
    enriched["Altitude ASL (m, NAVD88)"] = "unknown"
    if isinstance(postgis_entry, dict):
        enriched["PostGIS coords"] = str(postgis_entry.get("postgis_coords") or "")
        altitude_m = postgis_entry.get("altitude_asl_m")
        if isinstance(altitude_m, (float, int)):
            enriched["Altitude ASL (m, NAVD88)"] = format_decimal(float(altitude_m))
        block = normalize_text(postgis_entry.get("block"))
        if block:
            enriched["Block"] = block
    if "Nearest block (thingsboard)" in enriched:
        enriched["Nearest block (thingsboard)"] = nearest_block_for_field(
            enriched,
            field="Thingsboard coords",
            block_polygons=block_polygons,
            block_bounds=block_bounds,
        )
    if "Nearest block (postgis)" in enriched:
        enriched["Nearest block (postgis)"] = nearest_block_for_field(
            enriched,
            field="PostGIS coords",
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
    "ENRICHMENT_HEADERS",
    "enrich_row",
    "ensure_fieldnames",
    "extract_thingsboard_coordinates",
    "parse_float",
]
