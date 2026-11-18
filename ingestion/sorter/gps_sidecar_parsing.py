"""Parse supported GPS sidecar formats into longitude/latitude points.

This module owns CSV, GPX, and DJI-style SRT text and file parsing. Sidecar discovery and
ranking live in :mod:`ingestion.sorter.gps_sidecar`; coordinate validation lives in
:mod:`ingestion.sorter.gps_coordinates`.
"""

from __future__ import annotations

import csv
from collections.abc import Callable
from functools import partial
import io
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from GIS.scripts.xml_namespaces import local_name as _local_name
from ingestion.sorter.gps_coordinates import coerce_nonzero_gps_point
from common.values.text_values import ascii_alphanumeric_key as _ascii_alphanumeric_key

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
        key_map = {_ascii_alphanumeric_key(name): name for name in reader.fieldnames if name}
        lat_field = next(
            (key_map[key] for key in map(_ascii_alphanumeric_key, lat_keys) if key in key_map),
            None,
        )
        lon_field = next(
            (key_map[key] for key in map(_ascii_alphanumeric_key, lon_keys) if key in key_map),
            None,
        )
        if not lat_field or not lon_field:
            return []
        for row in reader:
            point = coerce_nonzero_gps_point(row.get(lon_field), row.get(lat_field))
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
        if _local_name(element.tag) not in {"trkpt", "wpt", "rtept"}:
            continue
        point = coerce_nonzero_gps_point(element.attrib.get("lon"), element.attrib.get("lat"))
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
            point = coerce_nonzero_gps_point(pending_lon, pending_lat)
            if point is not None:
                points.append(point)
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
    """Read a supported sidecar once and dispatch to its configured text parser.

    Args:
        path: CSV, GPX, or SRT sidecar path.

    Returns:
        Parsed points for the file type, or an empty list when the suffix is unsupported or the
        file cannot be read.
    """
    parser = _GPS_POINT_PARSERS.get(path.suffix.lower())
    if parser is None:
        return []
    text = _read_sidecar(path)
    return [] if text is None else parser(text)


def _label_pattern(labels: tuple[str, ...]) -> re.Pattern[str]:
    """Compile a case-insensitive coordinate label matcher for the given names."""
    escaped = "|".join(re.escape(label) for label in labels)
    return re.compile(rf"\b(?:{escaped})\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)


def _points_from_decimal_pairs(
    line: str,
    *,
    allow_reversed_pairs: bool,
) -> list[tuple[float, float]]:
    """Parse unlabeled pairs in match order without collecting intermediate matches."""
    points: list[tuple[float, float]] = []
    for match in DECIMAL_PAIR_RE.finditer(line):
        left = float(match.group(1))
        right = float(match.group(2))
        if abs(left) <= 90 and abs(right) <= 180:
            point = coerce_nonzero_gps_point(right, left)
        elif allow_reversed_pairs and abs(left) <= 180 and abs(right) <= 90:
            point = coerce_nonzero_gps_point(left, right)
        else:
            point = None
        if point is not None:
            points.append(point)
    return points


def _read_sidecar(path: Path) -> str | None:
    """Read one sidecar as replacement-tolerant UTF-8 text."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


_GPS_POINT_PARSERS: dict[str, Callable[[str], list[tuple[float, float]]]] = {
    ".csv": partial(
        parse_csv_points_text,
        lat_keys=("latitude", "lat"),
        lon_keys=("longitude", "lon"),
    ),
    ".gpx": parse_gpx_points_text,
    ".srt": partial(
        parse_labeled_or_pair_points,
        lat_labels=("latitude", "lat"),
        lon_labels=("longitude", "lon"),
        allow_reversed_pairs=False,
    ),
}

__all__ = [
    "parse_csv_points_text",
    "parse_gpx_points_text",
    "parse_labeled_or_pair_points",
    "parse_points_file",
]
