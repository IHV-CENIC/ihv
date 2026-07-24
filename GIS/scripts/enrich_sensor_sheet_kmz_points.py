"""Load and normalize KMZ point placemarks for sensor-sheet enrichment.

``enrich_sensor_sheet_kmz`` owns sensor-sheet matching and row expansion. This direct module
owns only XML/KMZ reading plus the normalized point records consumed by that matching layer.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from GIS.kmz.kml_tree_helpers import (
    child_text,
    iter_kml_descendants,
    iter_placemarks,
    visible_name,
)
from GIS.kmz.kml_text_helpers import (
    clean_kml_text,
    extract_description_euid,
    extract_fix_quality,
)
from GIS.scripts.coordinate_parsing import parse_first_kml_coordinate_point
from GIS.scripts.se0x_names import (
    normalize_kmz_name,
    se0x_parent_name,
    se0x_sensor_number,
)


def build_point_placemark(
    *,
    raw_name: str,
    raw_description: str,
    lat: float,
    lon: float,
) -> dict[str, Any]:
    """Build a normalized point-placemark record from parsed KML fields.

    Args:
        raw_name: KML placemark name.
        raw_description: KML placemark description.
        lat: Parsed latitude.
        lon: Parsed longitude.

    Returns:
        A normalized point record with matching text, description metadata, and SE0X identity.
    """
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
    """Parse normalized point placemarks from a KML document payload.

    Args:
        kml_payload: Raw XML payload from a KMZ ``doc.kml`` entry.

    Returns:
        Normalized point records for placemarks that contain a parseable point coordinate.

    Raises:
        xml.etree.ElementTree.ParseError: If ``kml_payload`` is not well-formed XML.
    """
    root = ET.fromstring(kml_payload)
    placemarks: list[dict[str, Any]] = []
    for placemark in iter_placemarks(root):
        point = next(iter_kml_descendants(placemark, "Point"), None)
        coordinates_text = child_text(point, "coordinates") if point is not None else ""
        coordinates = parse_first_kml_coordinate_point(coordinates_text)
        if coordinates is None:
            continue
        lon, lat = coordinates
        placemarks.append(
            build_point_placemark(
                raw_name=visible_name(placemark),
                raw_description=child_text(placemark, "description"),
                lat=lat,
                lon=lon,
            )
        )
    return placemarks


def load_kmz_points(kmz_path: Path) -> list[dict[str, Any]]:
    """Load normalized point placemarks from a KMZ archive's ``doc.kml`` entry.

    Args:
        kmz_path: KMZ archive to read.

    Returns:
        Normalized point placemark records from the archive's primary KML document.
    """
    with zipfile.ZipFile(kmz_path) as archive:
        return parse_point_placemarks(archive.read("doc.kml"))


def dedupe_points(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return point records without repeated name/coordinate combinations.

    Args:
        points: Normalized point records in candidate preference order.

    Returns:
        The first record for each exact name, latitude, and longitude combination.
    """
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
    """Build a stable candidate sort key that prefers exact point-name matches.

    Args:
        point: One normalized point record.
        preferred_names: Uppercase names preferred by the sensor-sheet match request.

    Returns:
        Exact/partial match rank followed by deterministic name and coordinate ordering.
    """
    name_upper = point["name_upper"]
    if name_upper in preferred_names:
        rank = 0
    elif any(term and term in name_upper for term in preferred_names):
        rank = 1
    else:
        rank = 2
    return (rank, name_upper, point["lat"], point["lon"])


__all__ = [
    "build_point_placemark",
    "dedupe_points",
    "load_kmz_points",
    "parse_point_placemarks",
    "point_sort_key",
]
