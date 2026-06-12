"""GPS sidecar parsing helpers for unsorted intake metadata."""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from typing import Any

LAT_RE = re.compile(r"\blatitude\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
LON_RE = re.compile(r"\blongitude\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
DECIMAL_PAIR_RE = re.compile(r"(-?\d{1,3}\.\d+)[,\s]+(-?\d{1,3}\.\d+)")
MRK_LAT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lat\b", re.IGNORECASE)
MRK_LON_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lon\b", re.IGNORECASE)
GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}


def parse_sidecar_gps_points_text(
    text: str,
    extension: str,
) -> list[tuple[float, float]]:
    """Parse GPS points from supported sidecar text into ``(lon, lat)`` pairs."""
    extension = extension.lower()
    if extension == ".csv":
        return parse_csv_points_text(text)
    if extension == ".gpx":
        return parse_gpx_points_text(text)
    if extension == ".srt":
        return parse_labeled_or_pair_points(text)
    if extension == ".mrk":
        return parse_mrk_points_text(text)
    return []


def parse_mrk_points_text(text: str) -> list[tuple[float, float]]:
    """Parse DJI MRK timestamp lines into ``(lon, lat)`` coordinate pairs."""

    points: list[tuple[float, float]] = []
    for line in text.splitlines():
        lat_match = MRK_LAT_RE.search(line)
        lon_match = MRK_LON_RE.search(line)
        if not lat_match or not lon_match:
            continue
        point = _coerce_point(lon_match.group(1), lat_match.group(1))
        if point is not None:
            points.append(point)
    return points


def build_sidecar_gps_summary(
    points: list[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None,
) -> dict[str, Any]:
    """Serialize summary metadata for a parsed sidecar GPS payload."""
    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    if reason is not None:
        summary["reason"] = reason
    return summary


def normalize_csv_key(value: str) -> str:
    """Normalize a CSV field name for flexible coordinate lookup."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def parse_csv_points_text(
    text: str,
    *,
    lat_keys: tuple[str, ...] = ("latitude",),
    lon_keys: tuple[str, ...] = ("longitude",),
) -> list[tuple[float, float]]:
    """Parse CSV sidecar rows into ``(lon, lat)`` coordinate pairs."""
    points: list[tuple[float, float]] = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            return []
        key_map = {normalize_csv_key(name): name for name in reader.fieldnames if name}
        lat_field = next(
            (key_map[key] for key in map(normalize_csv_key, lat_keys) if key in key_map),
            None,
        )
        lon_field = next(
            (key_map[key] for key in map(normalize_csv_key, lon_keys) if key in key_map),
            None,
        )
        if not lat_field or not lon_field:
            return []
        for row in reader:
            point = _coerce_point(row.get(lon_field), row.get(lat_field))
            if point is not None:
                points.append(point)
    except csv.Error:
        return []
    return points


def parse_gpx_points_text(text: str) -> list[tuple[float, float]]:
    """Parse GPX track, route, and waypoint nodes into ``(lon, lat)`` pairs."""
    points: list[tuple[float, float]] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return points
    for element in root.iter():
        if _strip_namespace(element.tag) not in {"trkpt", "wpt", "rtept"}:
            continue
        point = _coerce_point(element.attrib.get("lon"), element.attrib.get("lat"))
        if point is not None:
            points.append(point)
    return points


def parse_labeled_or_pair_points(
    text: str,
    *,
    lat_labels: tuple[str, ...] = ("latitude",),
    lon_labels: tuple[str, ...] = ("longitude",),
    allow_reversed_pairs: bool = True,
) -> list[tuple[float, float]]:
    """Extract labeled or unlabeled decimal GPS pairs from sidecar text."""
    points: list[tuple[float, float]] = []
    pending_lat: float | None = None
    pending_lon: float | None = None
    lat_pattern = _label_pattern(lat_labels)
    lon_pattern = _label_pattern(lon_labels)
    for line in text.splitlines():
        lat_match = lat_pattern.search(line)
        lon_match = lon_pattern.search(line)
        if lat_match:
            pending_lat = _coerce_float(lat_match.group(1))
        if lon_match:
            pending_lon = _coerce_float(lon_match.group(1))
        if pending_lat is not None and pending_lon is not None:
            points.append((pending_lon, pending_lat))
            pending_lat = None
            pending_lon = None
            continue
        points.extend(
            _points_from_decimal_pairs(
                line,
                allow_reversed_pairs=allow_reversed_pairs,
            )
        )
    return points


def _label_pattern(labels: tuple[str, ...]) -> re.Pattern[str]:
    """Compile a case-insensitive coordinate label matcher for the given names."""
    escaped = "|".join(re.escape(label) for label in labels)
    return re.compile(rf"\b(?:{escaped})\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)


def _points_from_decimal_pairs(
    line: str,
    *,
    allow_reversed_pairs: bool,
) -> list[tuple[float, float]]:
    """Parse unlabeled decimal coordinate pairs from one line of text."""
    points: list[tuple[float, float]] = []
    for first, second in DECIMAL_PAIR_RE.findall(line):
        left = _coerce_float(first)
        right = _coerce_float(second)
        if left is None or right is None:
            continue
        if abs(left) <= 90 and abs(right) <= 180:
            points.append((right, left))
        elif allow_reversed_pairs and abs(left) <= 180 and abs(right) <= 90:
            points.append((left, right))
    return points


def _coerce_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    """Return a validated ``(lon, lat)`` tuple when both values are numeric."""
    lon_value = _coerce_float(lon)
    lat_value = _coerce_float(lat)
    if lon_value is None or lat_value is None:
        return None
    if abs(lon_value) > 180 or abs(lat_value) > 90:
        return None
    return (lon_value, lat_value)


def _coerce_float(value: Any) -> float | None:
    """Convert a scalar-like value to ``float`` and ignore invalid inputs."""
    if value is None:
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _strip_namespace(tag: str) -> str:
    """Drop any XML namespace prefix from an element tag."""
    return tag.rsplit("}", 1)[-1]
