"""Parse supported GPS sidecar formats into longitude/latitude points.

This module owns CSV, GPX, and DJI-style SRT text and file parsing. Sidecar discovery and
ranking live in :mod:`scripts.ihv_sorter.gps_sidecar`; coordinate validation lives in
:mod:`scripts.ihv_sorter.gps_coordinates`.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from scripts.ihv_sorter.gps_coordinates import coerce_gps_point

DECIMAL_PAIR_RE = re.compile(r"(-?\d{1,3}\.\d+)[,\s]+(-?\d{1,3}\.\d+)")


def parse_csv_points_text(
    text: str,
    *,
    lat_keys: tuple[str, ...] = ("latitude",),
    lon_keys: tuple[str, ...] = ("longitude",),
) -> list[tuple[float, float]]:
    """Parse CSV text into coordinate pairs.

    Args:
        text: CSV content with a header row.
        lat_keys: Accepted latitude header names in preference order.
        lon_keys: Accepted longitude header names in preference order.

    Returns:
        Valid ``(longitude, latitude)`` pairs in source-row order. Malformed CSV and content
        without an accepted coordinate-column pair return an empty list.
    """
    points: list[tuple[float, float]] = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            return []
        key_map = {_normalize_csv_key(name): name for name in reader.fieldnames if name}
        lat_field = next(
            (key_map[key] for key in map(_normalize_csv_key, lat_keys) if key in key_map),
            None,
        )
        lon_field = next(
            (key_map[key] for key in map(_normalize_csv_key, lon_keys) if key in key_map),
            None,
        )
        if not lat_field or not lon_field:
            return []
        for row in reader:
            point = coerce_gps_point(row.get(lon_field), row.get(lat_field))
            if point is not None:
                points.append(point)
    except csv.Error:
        return []
    return points


def parse_gpx_points_text(text: str) -> list[tuple[float, float]]:
    """Parse GPX track, route, and waypoint nodes into coordinate pairs.

    Args:
        text: GPX XML content.

    Returns:
        Valid ``(longitude, latitude)`` pairs in document order, or an empty list for malformed
        XML.
    """
    points: list[tuple[float, float]] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return points
    for element in root.iter():
        if _strip_namespace(element.tag) not in {"trkpt", "wpt", "rtept"}:
            continue
        point = coerce_gps_point(element.attrib.get("lon"), element.attrib.get("lat"))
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
    """Extract labeled or unlabeled decimal coordinates from sidecar text.

    Args:
        text: Sidecar content to scan line by line.
        lat_labels: Accepted labels for latitude values.
        lon_labels: Accepted labels for longitude values.
        allow_reversed_pairs: Whether unlabeled pairs may already use longitude/latitude order.

    Returns:
        Extracted ``(longitude, latitude)`` pairs in source order.
    """
    points: list[tuple[float, float]] = []
    pending_lat: float | None = None
    pending_lon: float | None = None
    lat_pattern = _label_pattern(lat_labels)
    lon_pattern = _label_pattern(lon_labels)
    for line in text.splitlines():
        lat_match = lat_pattern.search(line)
        lon_match = lon_pattern.search(line)
        if lat_match:
            pending_lat = float(lat_match.group(1))
        if lon_match:
            pending_lon = float(lon_match.group(1))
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


def parse_points_file(path: Path) -> list[tuple[float, float]]:
    """Parse a supported GPS sidecar file based on its suffix.

    Args:
        path: CSV, GPX, or SRT sidecar path.

    Returns:
        Parsed points for the file type, or an empty list when the suffix is unsupported or the
        file cannot be read.
    """
    parser = _GPS_POINT_PARSERS.get(path.suffix.lower())
    if parser is None:
        return []
    return parser(path)


def _normalize_csv_key(value: str) -> str:
    """Normalize a CSV field name for flexible coordinate lookup."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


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
        left = float(first)
        right = float(second)
        if abs(left) <= 90 and abs(right) <= 180:
            points.append((right, left))
        elif allow_reversed_pairs and abs(left) <= 180 and abs(right) <= 90:
            points.append((left, right))
    return points


def _strip_namespace(tag: str) -> str:
    """Drop any XML namespace prefix from an element tag."""
    return tag.rsplit("}", 1)[-1]


def _read_sidecar(path: Path) -> str | None:
    """Read one sidecar as replacement-tolerant UTF-8 text."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _parse_gpx_points(path: Path) -> list[tuple[float, float]]:
    """Read and parse one GPX sidecar."""
    text = _read_sidecar(path)
    return [] if text is None else parse_gpx_points_text(text)


def _parse_csv_points(path: Path) -> list[tuple[float, float]]:
    """Read and parse one CSV sidecar with long or short coordinate headers."""
    text = _read_sidecar(path)
    if text is None:
        return []
    return parse_csv_points_text(
        text,
        lat_keys=("latitude", "lat"),
        lon_keys=("longitude", "lon"),
    )


def _parse_srt_points(path: Path) -> list[tuple[float, float]]:
    """Read and parse one DJI-style SRT sidecar."""
    text = _read_sidecar(path)
    if text is None:
        return []
    return parse_labeled_or_pair_points(
        text,
        lat_labels=("latitude", "lat"),
        lon_labels=("longitude", "lon"),
        allow_reversed_pairs=False,
    )


_GPS_POINT_PARSERS = {
    ".csv": _parse_csv_points,
    ".gpx": _parse_gpx_points,
    ".srt": _parse_srt_points,
}

__all__ = [
    "parse_csv_points_text",
    "parse_gpx_points_text",
    "parse_labeled_or_pair_points",
    "parse_points_file",
]
