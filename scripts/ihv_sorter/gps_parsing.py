"""GPS sidecar parsing and point-sequence sampling helpers.

This module handles raw GPS data extraction from common sidecar file formats (GPX, CSV, SRT)
plus mathematical helpers for sampling and aligning point sequences.

Spatial and block-polygon concerns live in ``kml_blocks``.
Sidecar file discovery lives in ``gps_sidecar``. ExifTool process execution lives in
``gps_exiftool`` and ExifTool text parsing lives in ``gps_exiftool_parsing``.
"""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path
from typing import Any

DECIMAL_PAIR_RE = re.compile(r"(-?\d{1,3}\.\d+)[,\s]+(-?\d{1,3}\.\d+)")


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
            point = coerce_gps_point(row.get(lon_field), row.get(lat_field))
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


def sample_gps_points(
    points: Sequence[tuple[float, float]],
    max_points: int,
) -> list[tuple[float, float]]:
    """Return an evenly spaced point sample while preserving sequence endpoints.

    Args:
        points: Input ``(lon, lat)`` point sequence.
        max_points: Maximum points to return, or zero for no point-count cap.

    Returns:
        A list containing all input points when under the cap, otherwise an endpoint-preserving
        evenly spaced sample.
    """
    if max_points <= 0 or len(points) <= max_points:
        return list(points)
    return [points[index] for index in evenly_spaced_indices(len(points), max_points)]


def _is_zero_zero_point(point: tuple[float, float]) -> bool:
    """Return whether ``point`` is the ExifTool placeholder coordinate."""
    lon, lat = point
    return abs(lon) < 1e-9 and abs(lat) < 1e-9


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


def coerce_gps_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    """Return a validated ``(lon, lat)`` tuple when both values are numeric."""
    lon_value = _coerce_float(lon)
    lat_value = _coerce_float(lat)
    if lon_value is None or lat_value is None:
        return None
    if abs(lon_value) > 180 or abs(lat_value) > 90:
        return None
    return (lon_value, lat_value)


def coerce_nonzero_gps_point(lon: Any, lat: Any) -> tuple[float, float] | None:
    """Return a valid non-placeholder ``(lon, lat)`` tuple.

    ExifTool often emits ``0,0`` for missing embedded GPS metadata. This helper keeps the
    ordinary coordinate range checks from :func:`coerce_gps_point` and rejects that placeholder
    so compact and CSV-style ExifTool parsers share the same validity rules.
    """
    point = coerce_gps_point(lon, lat)
    if point is None or _is_zero_zero_point(point):
        return None
    return point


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


def parse_gpx_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from a GPX file.

    Args:
        path: GPX file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return parse_gpx_points_text(text)


def parse_csv_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from a CSV file.

    Args:
        path: CSV file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return parse_csv_points_text(
        text,
        lat_keys=("latitude", "lat"),
        lon_keys=("longitude", "lon"),
    )


def parse_srt_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from DJI-style subtitle files when available.

    Args:
        path: SRT file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return parse_labeled_or_pair_points(
        text,
        lat_labels=("latitude", "lat"),
        lon_labels=("longitude", "lon"),
        allow_reversed_pairs=False,
    )


GPS_POINT_PARSERS = {
    ".csv": parse_csv_points,
    ".gpx": parse_gpx_points,
    ".srt": parse_srt_points,
}


def parse_points_file(path: Path) -> list[tuple[float, float]]:
    """Parse a supported GPS sidecar file based on its suffix.

    Args:
        path: Sidecar file path.

    Returns:
        Parsed points for the file type, or an empty list when unsupported.
    """
    parser = GPS_POINT_PARSERS.get(path.suffix.lower())
    if parser is None:
        return []
    return parser(path)


def sample_points_at_percent_intervals(
    points: list[tuple[float, float]],
    interval_percent: int = 10,
) -> list[tuple[float, float]]:
    """Return points sampled at fixed percent checkpoints from start to end.

    Args:
        points: Input point sequence.
        interval_percent: Percent spacing between checkpoints.

    Returns:
        Sampled points at regular percent intervals.
    """

    if not points:
        return []
    if len(points) == 1:
        return [points[0]]

    checkpoints = list(range(0, 101, max(1, interval_percent)))
    last_idx = len(points) - 1
    indices = {round((pct / 100.0) * last_idx) for pct in checkpoints}
    return [points[idx] for idx in sorted(indices)]


def evenly_spaced_indices(total: int, sample_count: int) -> list[int]:
    """Return up to ``sample_count`` evenly spaced indices across a sequence.

    Args:
        total: Total number of items in the sequence.
        sample_count: Desired number of samples.

    Returns:
        Evenly spaced indices into the sequence.
    """

    if total <= 0:
        return []
    sample_count = max(1, sample_count)
    if total <= sample_count:
        return list(range(total))
    if sample_count == 1:
        return [0]

    raw = [round(i * (total - 1) / (sample_count - 1)) for i in range(sample_count)]
    seen: set[int] = set()
    out: list[int] = []
    for idx in raw:
        if idx not in seen:
            seen.add(idx)
            out.append(idx)
    return out


def aligned_point_indices(point_count: int, file_count: int) -> list[int]:
    """Align a point sequence to a file sequence.

    Args:
        point_count: Number of points available.
        file_count: Number of files to align.

    Returns:
        Point indices aligned across the file sequence.
    """
    if point_count <= 0 or file_count <= 0:
        return []
    if file_count == 1:
        return [0]

    last_point_index = point_count - 1
    return [round(index * last_point_index / (file_count - 1)) for index in range(file_count)]


__all__ = [
    "aligned_point_indices",
    "coerce_gps_point",
    "coerce_nonzero_gps_point",
    "evenly_spaced_indices",
    "parse_csv_points",
    "parse_csv_points_text",
    "parse_gpx_points",
    "parse_gpx_points_text",
    "parse_labeled_or_pair_points",
    "parse_points_file",
    "parse_srt_points",
    "sample_gps_points",
    "sample_points_at_percent_intervals",
]
