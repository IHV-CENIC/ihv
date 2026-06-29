"""GPS sidecar loading, parsing, and summary helpers for intake metadata."""

from __future__ import annotations

import re
import csv
from collections.abc import Mapping
from typing import Any

from map.ingestion.altitude_metadata import altitude_summary, coerce_altitude_m
from map.ingestion.metadata_report_files import SidecarLoader
from scripts.ihv_sorter.gps_parsing import (
    coerce_gps_point,
    parse_csv_points_text,
    parse_gpx_points_text,
    parse_labeled_or_pair_points,
)

MRK_LAT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lat\b", re.IGNORECASE)
MRK_LON_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*Lon\b", re.IGNORECASE)
MRK_ALT_RE = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*,\s*(Ellh|HMSL|Alt|Altitude)\b",
    re.IGNORECASE,
)
SRT_ALT_FIELD_RE = re.compile(
    r"(?:^|[\[\s,;])"
    r"(?P<label>"
    r"rel_alt|relative_alt|relative_altitude|relativealtitude|"
    r"abs_alt|absolute_alt|absolute_altitude|absolutealtitude|"
    r"gps_alt|gps_altitude|gpsaltitude|altitude|alt"
    r")\s*[:=]\s*"
    r"(?P<value>[-+]?(?:\d+(?:\.\d*)?|\.\d+))",
    re.IGNORECASE,
)
GPX_ELEVATION_RE = re.compile(r"<ele>\s*([^<]+?)\s*</ele>", re.IGNORECASE)
GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}
PARSEABLE_GPS_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".mrk", ".srt"}
MAX_SERIALIZED_GPS_POINTS = 500
_RELATIVE_ALTITUDE_LABELS = ("relalt", "relativealt", "relativealtitude")
_ABSOLUTE_ALTITUDE_LABELS = (
    "hmsl",
    "gpsalt",
    "gpsaltitude",
    "absalt",
    "absolutealt",
    "absolutealtitude",
    "ellh",
    "ele",
    "elevation",
    "alt",
    "altitude",
)


def sidecar_gps_metadata(
    bucket: str,
    key: str,
    extension: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    """Load and summarize GPS hints from a supported text sidecar object.

    Args:
        bucket: S3 bucket that owns the sidecar object.
        key: Object key for the sidecar file.
        extension: Lowercase sidecar extension, including the leading dot.
        endpoint_url: Optional S3 endpoint passed through to the loader.
        max_sidecar_bytes: Maximum sidecar byte count the loader may read.
        parse_sidecar_content: Whether content parsing is enabled for this report run.
        sidecar_loader: Callable that returns sidecar text or ``None`` when the object should
            not be loaded.

    Returns:
        Serialized sidecar GPS metadata with parse status, point counts, optional sampled
        points, and altitude summary fields when present.
    """

    if not parse_sidecar_content:
        return {
            "parsed": False,
            "reason": "sidecar content parsing disabled",
            "point_count": 0,
        }
    if extension not in PARSEABLE_GPS_SIDECAR_EXTENSIONS:
        return {
            "parsed": False,
            "reason": "unsupported GPS sidecar text extension",
            "point_count": 0,
        }
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {
            "parsed": False,
            "reason": "not loaded or exceeded max_sidecar_bytes",
            "point_count": 0,
        }
    points = parse_sidecar_gps_points_text(text, extension)
    altitudes = parse_sidecar_altitudes_text(text, extension)
    metadata = build_sidecar_gps_summary(
        points,
        parsed=True,
        reason=None,
        altitudes=altitudes,
    )
    if points:
        metadata["points"] = [
            list(point) for point in _sample_gps_points(points, MAX_SERIALIZED_GPS_POINTS)
        ]
    return metadata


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


def parse_sidecar_altitudes_text(text: str, extension: str) -> list[float]:
    """Parse altitude samples from supported sidecar text."""

    extension = extension.lower()
    if extension == ".csv":
        return _parse_csv_altitudes_text(text)
    if extension == ".gpx":
        return _parse_gpx_altitudes_text(text)
    if extension == ".srt":
        return _parse_srt_altitudes_text(text)
    if extension == ".mrk":
        return _parse_mrk_altitudes_text(text)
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


def _parse_srt_altitudes_text(text: str) -> list[float]:
    """Parse preferred DJI subtitle altitude fields one caption line at a time."""

    altitudes: list[float] = []
    for line in text.splitlines():
        altitude = _preferred_altitude_from_matches(
            {
                _normalize_altitude_label(match.group("label")): match.group("value")
                for match in SRT_ALT_FIELD_RE.finditer(line)
            }
        )
        if altitude is not None:
            altitudes.append(altitude)
    return altitudes


def _parse_csv_altitudes_text(text: str) -> list[float]:
    """Parse altitude columns from CSV sidecars."""

    rows = csv.DictReader(text.splitlines())
    altitudes: list[float] = []
    for row in rows:
        altitude = _preferred_altitude_from_matches(
            {
                _normalize_altitude_label(key): value
                for key, value in row.items()
                if key is not None
            }
        )
        if altitude is not None:
            altitudes.append(altitude)
    return altitudes


def _parse_gpx_altitudes_text(text: str) -> list[float]:
    """Parse GPX trackpoint elevations."""

    return [
        altitude
        for altitude in (
            coerce_altitude_m(match.group(1)) for match in GPX_ELEVATION_RE.finditer(text)
        )
        if altitude is not None
    ]


def _parse_mrk_altitudes_text(text: str) -> list[float]:
    """Parse DJI MRK altitude fields."""

    altitudes: list[float] = []
    for line in text.splitlines():
        altitude = _preferred_altitude_from_matches(
            {
                _normalize_altitude_label(match.group(2)): match.group(1)
                for match in MRK_ALT_RE.finditer(line)
            }
        )
        if altitude is not None:
            altitudes.append(altitude)
    return altitudes


def _preferred_altitude_from_matches(matches: Mapping[str, Any]) -> float | None:
    """Return the best altitude value, preferring relative flight height."""

    for labels in (_RELATIVE_ALTITUDE_LABELS, _ABSOLUTE_ALTITUDE_LABELS):
        for label in labels:
            altitude = coerce_altitude_m(matches.get(label))
            if altitude is not None:
                return altitude
    return None


def _normalize_altitude_label(label: str) -> str:
    """Normalize altitude labels from Exif, SRT, CSV, or MRK text."""

    return re.sub(r"[^a-z0-9]", "", label.lower())


def build_sidecar_gps_summary(
    points: list[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None,
    altitudes: list[float] | None = None,
) -> dict[str, Any]:
    """Serialize summary metadata for a parsed sidecar GPS payload."""
    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    summary.update(altitude_summary(altitudes))
    if reason is not None:
        summary["reason"] = reason
    return summary


def _sample_gps_points(
    points: list[tuple[float, float]],
    max_points: int,
) -> list[tuple[float, float]]:
    """Return a bounded, evenly spaced sample of parsed GPS points."""

    if len(points) <= max_points:
        return list(points)
    if max_points <= 1:
        return [points[0]]
    last_index = len(points) - 1
    return [
        points[round(index * last_index / (max_points - 1))] for index in range(max_points)
    ]
