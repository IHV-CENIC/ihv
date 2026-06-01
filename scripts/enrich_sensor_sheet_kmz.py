"""KMZ placemark helpers for sensor-sheet enrichment."""

from __future__ import annotations

import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.coordinate_parsing import format_coordinate_pair
from scripts.enrich_sensor_sheet_inventory import inventory_base_name
from scripts.kml_text_helpers import (
    PLACEMARK_RE,
    clean_fix_value,
    clean_kml_text,
    extract_description_euid,
    extract_fix_quality,
    parse_tag_content,
)
from scripts.se0x_names import normalize_kmz_name, se0x_parent_name, se0x_sensor_number
from scripts.text_normalization import normalize_eui_hint, normalize_text

KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}
REFRESHED_HEADERS = {
    "Fix",
    "Thingsboard coords",
    "kmz coords",
    "Nearest block (thingsboard)",
    "Nearest block (kmz)",
}


def parse_point_coordinates(value: str) -> tuple[float, float] | None:
    """Parse a KML point coordinate string into ``(lon, lat)`` form."""
    chunks = [chunk for chunk in value.replace("\n", " ").split() if chunk]
    if not chunks:
        return None
    parts = chunks[0].split(",")
    if len(parts) < 2:
        return None
    try:
        lon = float(parts[0])
        lat = float(parts[1])
    except ValueError:
        return None
    return lon, lat


def build_point_placemark(
    *,
    raw_name: str,
    raw_description: str,
    lat: float,
    lon: float,
) -> dict[str, Any]:
    """Build the normalized placemark record shared by both KML parsing paths."""
    name = normalize_kmz_name(clean_kml_text(raw_name))
    description = clean_kml_text(raw_description)
    search_text = " ".join(part for part in (name, description) if part).upper()
    parent_name = se0x_parent_name(name) or ""
    sensor_number = se0x_sensor_number(name)
    return {
        "name": name,
        "name_upper": name.upper(),
        "search_text": search_text,
        "description": description,
        "fix_quality": extract_fix_quality(raw_description),
        "euid": extract_description_euid(raw_description),
        "lat": lat,
        "lon": lon,
        "parent_name": parent_name,
        "parent_name_upper": parent_name.upper(),
        "sensor_number": sensor_number,
        "is_photo": name.upper().startswith("PHOTO "),
    }


def parse_point_placemarks(kml_payload: bytes) -> list[dict[str, Any]]:
    """Parse point placemarks from a KML payload using XML parsing."""
    root = ET.fromstring(kml_payload)
    placemarks: list[dict[str, Any]] = []
    for placemark in root.findall(".//kml:Placemark", KML_NS):
        coordinates_text = placemark.findtext(
            ".//kml:Point/kml:coordinates",
            default="",
            namespaces=KML_NS,
        )
        coordinates = parse_point_coordinates(coordinates_text)
        if coordinates is None:
            continue
        lon, lat = coordinates
        raw_description = placemark.findtext("kml:description", default="", namespaces=KML_NS)
        placemarks.append(
            build_point_placemark(
                raw_name=placemark.findtext("kml:name", default="", namespaces=KML_NS),
                raw_description=raw_description,
                lat=lat,
                lon=lon,
            )
        )
    return placemarks


def parse_point_placemarks_regex(kml_payload: bytes) -> list[dict[str, Any]]:
    """Parse point placemarks from KML text with the shared regex helpers."""
    text = kml_payload.decode("utf-8", errors="ignore")
    placemarks: list[dict[str, Any]] = []
    for fragment in PLACEMARK_RE.findall(text):
        if "<Point" not in fragment or "<coordinates>" not in fragment:
            continue
        coordinates_text = clean_kml_text(parse_tag_content(fragment, "coordinates"))
        coordinates = parse_point_coordinates(coordinates_text)
        if coordinates is None:
            continue
        lon, lat = coordinates
        raw_description = parse_tag_content(fragment, "description")
        placemarks.append(
            build_point_placemark(
                raw_name=parse_tag_content(fragment, "name"),
                raw_description=raw_description,
                lat=lat,
                lon=lon,
            )
        )
    return placemarks


def load_kmz_points(kmz_path: Path) -> list[dict[str, Any]]:
    """Load point placemarks from the KMZ, falling back to regex parsing if needed."""
    with zipfile.ZipFile(kmz_path) as archive:
        payload = archive.read("doc.kml")
        try:
            return parse_point_placemarks(payload)
        except ET.ParseError:
            return parse_point_placemarks_regex(payload)


def dedupe_points(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate placemarks that share the same name and coordinates."""
    seen: set[tuple[str, float, float]] = set()
    unique: list[dict[str, Any]] = []
    for point in points:
        key = (point["name"], point["lat"], point["lon"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(point)
    return unique


def point_sort_key(
    point: dict[str, Any],
    preferred_names: set[str],
) -> tuple[int, str, float, float]:
    """Build the sort key that prefers exact-name placemark matches."""
    name_upper = point["name_upper"]
    if name_upper in preferred_names:
        rank = 0
    elif any(term and term in name_upper for term in preferred_names):
        rank = 1
    else:
        rank = 2
    return (rank, name_upper, point["lat"], point["lon"])


def match_kmz_points(
    row: dict[str, str],
    *,
    placemarks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Match a sheet row to the most relevant KMZ placemarks."""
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
    """Render matched KMZ placemarks into the CSV coordinate field format."""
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
    """Choose the best fix-quality value from the matched placemarks."""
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
    """Collapse SE0X parent rows to the canonical parent placemark when available."""
    parent_name = se0x_parent_name(device_name)
    if not parent_name or normalize_kmz_name(device_name) != parent_name:
        return points

    parent_upper = parent_name.upper()
    exact_parent_points = [
        point
        for point in points
        if normalize_text(point.get("name_upper")) == parent_upper
    ]
    if not exact_parent_points:
        return points
    return [exact_parent_points[0]]


def reset_refreshed_fields(row: dict[str, str]) -> dict[str, str]:
    """Clear the fields that this enrichment workflow always recomputes."""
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
    """Add missing SE0X child sensor rows inferred from the KMZ placemarks."""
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
