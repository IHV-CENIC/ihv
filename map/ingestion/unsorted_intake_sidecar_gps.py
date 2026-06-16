"""GPS sidecar parsing helpers for unsorted intake metadata."""

from __future__ import annotations

import re
from typing import Any

from scripts.ihv_sorter.gps_parsing import (
    coerce_gps_point,
    parse_csv_points_text,
    parse_gpx_points_text,
    parse_labeled_or_pair_points,
)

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
        point = coerce_gps_point(lon_match.group(1), lat_match.group(1))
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
