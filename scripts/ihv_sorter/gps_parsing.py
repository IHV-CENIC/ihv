"""GPS file format parsing and point-sequence sampling helpers.

This module handles raw GPS data extraction from common sidecar file formats (GPX, CSV, SRT)
plus mathematical helpers for sampling and aligning point sequences.

Spatial and block-polygon concerns live in ``kml_blocks``.
Sidecar file discovery and exiftool extraction live in ``gps_sidecar``.
"""

from __future__ import annotations

from pathlib import Path
from map.ingestion.unsorted_intake_sidecar_gps import (
    parse_csv_points_text,
    parse_gpx_points_text,
    parse_labeled_or_pair_points,
)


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
    "evenly_spaced_indices",
    "parse_csv_points",
    "parse_gpx_points",
    "parse_points_file",
    "parse_srt_points",
    "sample_points_at_percent_intervals",
]
