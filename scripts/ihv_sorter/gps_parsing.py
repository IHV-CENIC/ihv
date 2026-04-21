"""GPS file format parsing and point-sequence sampling helpers.

This module handles raw GPS data extraction from common sidecar file formats (GPX, CSV, SRT)
plus mathematical helpers for sampling and aligning point sequences.

Spatial and block-polygon concerns live in ``kml_blocks``.
Sidecar file discovery and exiftool extraction live in ``gps_sidecar``.
"""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import SupportsFloat



def append_point(
    points: list[tuple[float, float]],
    *,
    lat_raw: str | SupportsFloat,
    lon_raw: str | SupportsFloat,
) -> None:
    """Append one point when the raw coordinate values are parseable.

    Args:
        points: Mutable point list to extend.
        lat_raw: Raw latitude value.
        lon_raw: Raw longitude value.
    """
    try:
        lat = float(lat_raw)
        lon = float(lon_raw)
    except (TypeError, ValueError):
        return
    points.append((lon, lat))


def parse_gpx_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from a GPX file.

    Args:
        path: GPX file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return []

    points: list[tuple[float, float]] = []
    for elem in tree.iter():
        tag = elem.tag.lower()
        if not (tag.endswith("trkpt") or tag.endswith("wpt") or tag.endswith("rtept")):
            continue
        lat_raw = elem.attrib.get("lat")
        lon_raw = elem.attrib.get("lon")
        if not lat_raw or not lon_raw:
            continue
        append_point(points, lat_raw=lat_raw, lon_raw=lon_raw)
    return points


def _norm_key(value: str) -> str:
    """Normalize a CSV field name for coordinate lookup.

    Args:
        value: Raw CSV field name.

    Returns:
        The normalized lookup key.
    """
    return value.strip().lower().replace("_", "")


def parse_csv_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from a CSV file.

    Args:
        path: CSV file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """
    points: list[tuple[float, float]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                return []
            key_map = {_norm_key(name): name for name in reader.fieldnames if name}
            lat_field = key_map.get("latitude") or key_map.get("lat")
            lon_field = key_map.get("longitude") or key_map.get("lon")
            if not lat_field or not lon_field:
                return []

            for row in reader:
                append_point(
                    points,
                    lat_raw=(row.get(lat_field) or "").strip(),
                    lon_raw=(row.get(lon_field) or "").strip(),
                )
    except OSError:
        return []

    return points


def parse_srt_points(path: Path) -> list[tuple[float, float]]:
    """Parse GPS points from DJI-style subtitle files when available.

    Args:
        path: SRT file path.

    Returns:
        Parsed ``(lon, lat)`` points, or an empty list when parsing fails.
    """

    points: list[tuple[float, float]] = []
    lat_pat = re.compile(r"lat(?:itude)?\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
    lon_pat = re.compile(r"lon(?:gitude)?\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
    pair_pat = re.compile(r"(-?\d{1,3}\.\d+)\s*[,\s]\s*(-?\d{1,3}\.\d+)")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    for line in text.splitlines():
        lat_match = lat_pat.search(line)
        lon_match = lon_pat.search(line)
        if lat_match and lon_match:
            append_point(
                points,
                lat_raw=lat_match.group(1),
                lon_raw=lon_match.group(1),
            )
            continue

        pair_match = pair_pat.search(line)
        if not pair_match:
            continue
        try:
            first = float(pair_match.group(1))
            second = float(pair_match.group(2))
        except ValueError:
            continue

        if abs(first) <= 90 and abs(second) <= 180:
            append_point(points, lat_raw=first, lon_raw=second)

    return points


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
    "evenly_spaced_indices",
    "parse_csv_points",
    "parse_gpx_points",
    "parse_points_file",
    "parse_srt_points",
    "sample_points_at_percent_intervals",
]
