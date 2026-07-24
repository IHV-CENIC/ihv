"""Match normalized KMZ point records and expand sensor-sheet rows.

Raw KMZ archive parsing and point-record normalization belong to
``enrich_sensor_sheet_kmz_points``. This module owns only matching, CSV formatting, fix-quality
selection, and SE0X-specific row policy.
"""

from __future__ import annotations

from typing import Any

from GIS.kmz.kml_text_helpers import clean_fix_value
from GIS.scripts.coordinate_parsing import format_coordinate_pair
from GIS.scripts.enrich_sensor_sheet_kmz_points import (
    dedupe_points,
    point_sort_key,
)
from GIS.scripts.enrich_sensor_sheet_inventory import inventory_base_name
from GIS.scripts.se0x_names import (
    normalize_kmz_name,
    se0x_parent_name,
    se0x_sensor_number,
)
from GIS.scripts.text_normalization import normalize_eui_hint, normalize_text

REFRESHED_HEADERS = {
    "Fix",
    "Thingsboard coords",
    "kmz coords",
    "Nearest block (thingsboard)",
    "Nearest block (kmz)",
}


def match_kmz_points(
    row: dict[str, str],
    *,
    placemarks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Match one sensor-sheet row to its most relevant normalized KMZ points.

    Args:
        row: Sensor-sheet row containing device-name and optional EUI hints.
        placemarks: Normalized point records loaded from the current KMZ source.

    Returns:
        De-duplicated point records in exact-name, partial-name, then stable-coordinate order.
    """
    gis_device_name = normalize_text(row.get("Device Name"))
    inventory_name = normalize_text(row.get("IDB Device Name"))
    base_name = inventory_base_name(inventory_name)
    if se0x_sensor_number(gis_device_name) is not None:
        exact_names = {normalize_kmz_name(gis_device_name).upper()}
    else:
        exact_names = {
            normalize_kmz_name(name).upper()
            for name in (gis_device_name, inventory_name, base_name)
            if name and "###" not in name
        }

    eui_terms: set[str] = set()
    eui_hint = normalize_eui_hint(row.get("Match with EUI"))
    if eui_hint:
        eui_terms.add(eui_hint.upper())
    dev_eui = normalize_text(row.get("euid")).lower()
    if dev_eui:
        eui_terms.add(dev_eui[-5:].upper())

    exact_matches: list[dict[str, Any]] = []
    partial_matches: list[dict[str, Any]] = []
    suffix_matches: list[dict[str, Any]] = []
    for point in placemarks:
        if point["is_photo"]:
            continue
        name_upper = point["name_upper"]
        search_text = point["search_text"]
        if any(name_upper == term for term in exact_names):
            exact_matches.append(point)
            continue
        if any(term in search_text for term in exact_names):
            partial_matches.append(point)
            continue
        if any(term in search_text for term in eui_terms):
            suffix_matches.append(point)

    if exact_matches:
        matches = dedupe_points(exact_matches)
    else:
        matches = dedupe_points(partial_matches + suffix_matches)
    return sorted(matches, key=lambda point: point_sort_key(point, exact_names))


def format_kmz_points(
    points: list[dict[str, Any]],
    *,
    canonical_name: str,
    gis_device_name: str,
) -> str:
    """Render matched KMZ points into the sensor-sheet coordinate field format.

    Args:
        points: Matched normalized KMZ point records.
        canonical_name: Workbook-backed device name, when available.
        gis_device_name: Original GIS sensor-sheet device name.

    Returns:
        A pipe-delimited coordinate string, adding point labels when the match is ambiguous.
    """
    if not points:
        return ""
    preferred_names = {name.upper() for name in (canonical_name, gis_device_name) if name}
    multiple = len(points) > 1
    rendered: list[str] = []
    for point in points:
        coords = format_coordinate_pair(lat=point["lat"], lon=point["lon"])
        label_needed = multiple or point["name_upper"] not in preferred_names
        if label_needed and point["name"]:
            rendered.append(f"{point['name']}: {coords}")
        else:
            rendered.append(coords)
    return " | ".join(rendered)


def select_fix_quality(points: list[dict[str, Any]], *, preferred_name: str) -> str:
    """Choose the preferred non-empty fix-quality value from matched KMZ points.

    Args:
        points: Matched normalized KMZ point records.
        preferred_name: Device name whose exact point should take priority.

    Returns:
        The exact-name fix quality when present, otherwise the first valid point value.
    """
    preferred_upper = normalize_kmz_name(preferred_name).upper()
    for point in points:
        if point.get("name_upper") == preferred_upper:
            candidate = clean_fix_value(point.get("fix_quality"))
            if candidate:
                return candidate

    fixes = [clean_fix_value(point.get("fix_quality")) for point in points]
    fixes = [fix for fix in fixes if fix]
    if fixes:
        return fixes[0]
    return ""


def se0x_parent_primary_point(
    points: list[dict[str, Any]],
    *,
    device_name: str,
) -> list[dict[str, Any]]:
    """Prefer the canonical parent placemark for an SE0X parent sensor row.

    Args:
        points: KMZ points matched for the current row.
        device_name: Sensor-sheet device name.

    Returns:
        The original points unless ``device_name`` names an SE0X parent with an exact parent
        placemark, in which case returns only that parent point.
    """
    parent_name = se0x_parent_name(device_name)
    if not parent_name or normalize_kmz_name(device_name) != parent_name:
        return points

    parent_upper = parent_name.upper()
    exact_parent_points = [
        point for point in points if normalize_text(point.get("name_upper")) == parent_upper
    ]
    if not exact_parent_points:
        return points
    return [exact_parent_points[0]]


def reset_refreshed_fields(row: dict[str, str]) -> dict[str, str]:
    """Return a row copy with enrichment-owned fields cleared for recomputation.

    Args:
        row: Parent sensor-sheet row used to create an inferred child row.

    Returns:
        A copy with every present field in ``REFRESHED_HEADERS`` reset to an empty value.
    """
    updated = dict(row)
    for field in REFRESHED_HEADERS:
        if field in updated:
            updated[field] = ""
    return updated


def expand_se0x_sensor_rows(
    rows: list[dict[str, str]],
    *,
    placemarks: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Add missing SE0X child sensor rows inferred from normalized KMZ points.

    Args:
        rows: Merged sensor-sheet rows in their desired output order.
        placemarks: Normalized point records that identify SE0X parent/child relationships.

    Returns:
        ``rows`` with missing SE0X child rows inserted after their parent rows, preserving
        existing child rows and clearing fields that enrichment recomputes.
    """
    sensor_numbers_by_parent: dict[str, set[int]] = {}
    for point in placemarks:
        parent_name = normalize_text(point.get("parent_name"))
        sensor_number = point.get("sensor_number")
        if not parent_name or not isinstance(sensor_number, int):
            continue
        sensor_numbers_by_parent.setdefault(parent_name.upper(), set()).add(sensor_number)

    expanded_rows: list[dict[str, str]] = []
    existing_names = {
        normalize_kmz_name(normalize_text(row.get("Device Name"))).upper()
        for row in rows
        if normalize_text(row.get("Device Name"))
    }
    for row in rows:
        expanded_rows.append(row)
        parent_name = normalize_text(row.get("Device Name"))
        if se0x_parent_name(parent_name) != parent_name:
            continue

        for sensor_number in sorted(sensor_numbers_by_parent.get(parent_name.upper(), set())):
            sensor_name = f"{parent_name} Sensor {sensor_number}"
            if sensor_name.upper() in existing_names:
                continue

            child_row = reset_refreshed_fields(row)
            child_row["Device Name"] = sensor_name
            label = normalize_text(child_row.get("Label"))
            if label:
                child_row["Label"] = f"{label} Sensor {sensor_number}"
            expanded_rows.append(child_row)
            existing_names.add(sensor_name.upper())

    return expanded_rows
