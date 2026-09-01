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
from GIS.scripts.enrich_sensor_sheet_reference import (
    SensorSheetEnrichmentReference,
    SensorSheetRowEvidence,
)
from GIS.scripts.text_normalization import clean_fix_value
from scripts.text_values import collapsed_text as _collapsed_text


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
    reference: SensorSheetEnrichmentReference,
) -> dict[str, str]:
    """Enrich one sensor-sheet row from inventory, ThingsBoard, and PostGIS evidence.

    Args:
        row: Merged sensor-sheet row to refresh.
        reference: Typed source indexes and vineyard geometry for evidence resolution.

    Returns:
        A copied row with coordinate provenance, altitude, firmware, fix quality, and block
        values updated.

    Examples:
        >>> result = enrich_row(
        ...     {"Device Name": "Probe-1", "IDB Device Name": "Probe-1", "euid": ""},
        ...     reference=SensorSheetEnrichmentReference({}, {}, {}, {}, {}, {}),
        ... )
        >>> result["IDB Device Name"]
        'Probe-1'
    """
    evidence = reference.evidence_for(row)
    enriched = dict(row)
    enriched["IDB Device Name"] = evidence.inventory_name
    enriched["euid"] = evidence.dev_eui
    enriched["Fix"] = clean_fix_value(enriched.get("Fix"))
    _apply_thingsboard_evidence(enriched, evidence)
    _apply_postgis_evidence(enriched, evidence)
    _apply_block_evidence(enriched, reference=reference)
    return enriched


def _apply_thingsboard_evidence(
    enriched: dict[str, str],
    evidence: SensorSheetRowEvidence,
) -> None:
    """Project matched ThingsBoard coordinates and firmware into one row."""

    enriched["Thingsboard coords"] = ""
    enriched["Firmware version"] = "unknown"
    if evidence.thingsboard is not None:
        enriched["Thingsboard coords"] = evidence.thingsboard.get("thingsboard_coords", "")
        enriched["Firmware version"] = evidence.thingsboard.get("firmware_version", "unknown")


def _apply_postgis_evidence(
    enriched: dict[str, str],
    evidence: SensorSheetRowEvidence,
) -> None:
    """Project matched PostGIS coordinates, altitude, and block into one row."""

    enriched["PostGIS coords"] = ""
    enriched["Altitude ASL (m, NAVD88)"] = "unknown"
    if evidence.postgis is not None:
        enriched["PostGIS coords"] = str(evidence.postgis.get("postgis_coords") or "")
        altitude_m = evidence.postgis.get("altitude_asl_m")
        if isinstance(altitude_m, (float, int)):
            enriched["Altitude ASL (m, NAVD88)"] = format_decimal(float(altitude_m))
        block = _collapsed_text(evidence.postgis.get("block"))
        if block:
            enriched["Block"] = block


def _apply_block_evidence(
    enriched: dict[str, str],
    *,
    reference: SensorSheetEnrichmentReference,
) -> None:
    """Project nearest-block suggestions and inferred canonical block into one row."""

    if "Nearest block (thingsboard)" in enriched:
        enriched["Nearest block (thingsboard)"] = nearest_block_for_field(
            enriched,
            field="Thingsboard coords",
            block_polygons=reference.block_polygons,
            block_bounds=reference.block_bounds,
        )
    if "Nearest block (postgis)" in enriched:
        enriched["Nearest block (postgis)"] = nearest_block_for_field(
            enriched,
            field="PostGIS coords",
            block_polygons=reference.block_polygons,
            block_bounds=reference.block_bounds,
        )
    inferred_block = infer_block_from_coords(
        enriched,
        block_polygons=reference.block_polygons,
        block_bounds=reference.block_bounds,
    )
    if inferred_block:
        enriched["Block"] = inferred_block


__all__ = [
    "ENRICHMENT_HEADERS",
    "enrich_row",
    "ensure_fieldnames",
    "extract_thingsboard_coordinates",
    "parse_float",
]
