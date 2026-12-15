"""ExifTool GPS text parsing helpers shared by sorter and map ingestion."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

from ingestion.gps.gps_coordinates import coerce_nonzero_gps_point, is_zero_gps_point
from ingestion.gps.gps_sampling import evenly_spaced_indices, sample_gps_points

EXIFTOOL_DMS_COORD_RE = re.compile(
    r"""
    (?P<deg>\d+(?:\.\d+)?)\s*deg\s+
    (?P<min>\d+(?:\.\d+)?)'\s+
    (?P<sec>\d+(?:\.\d+)?)"?\s*
    (?P<hemisphere>[NSEW])
    """,
    re.IGNORECASE | re.VERBOSE,
)


def parse_exiftool_latlon_lines(
    text: str,
    *,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Parse compact ExifTool ``lat,lon`` output into sampled GPS points.

    Args:
        text: ExifTool output containing one latitude/longitude pair per line.
        sample_every: Raw valid-record cadence to keep before applying ``max_points``.
        max_points: Maximum points to return, or zero for no point-count cap.

    Returns:
        Valid ``(lon, lat)`` points sampled across the full parsed stream while preserving
        endpoints when ``max_points`` is positive.
    """
    points: list[tuple[float, float]] = []
    record_index = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or "," not in line:
            continue
        latlon = line.split(",", 1)
        point = coerce_nonzero_gps_point(latlon[1], latlon[0])
        if point is None:
            continue
        if sample_every <= 1 or record_index % sample_every == 0:
            points.append(point)
        record_index += 1
    return sample_gps_points(points, max_points)


def parse_insta360_embedded_gps_text(
    text: str,
    *,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Parse expanded ExifTool Insta360 GPS telemetry blocks.

    Args:
        text: Expanded ExifTool output with repeated ``GPS Latitude`` and ``GPS Longitude``
            fields.
        sample_every: Raw valid-record cadence to keep before applying ``max_points``.
        max_points: Maximum points to return, or zero for no point-count cap.

    Returns:
        Valid ``(lon, lat)`` points sampled across the full parsed stream while preserving
        endpoints when ``max_points`` is positive.
    """
    points: list[tuple[float, float]] = []
    pending_lat: float | None = None
    pending_lon: float | None = None
    record_index = 0
    for raw in text.splitlines():
        key, separator, value = raw.partition(":")
        if not separator:
            continue
        normalized_key = key.strip().lower()
        coordinate = _parse_exiftool_coordinate(value.strip())
        if normalized_key == "gps latitude":
            pending_lat = coordinate
        elif normalized_key == "gps longitude":
            pending_lon = coordinate
        else:
            continue
        if pending_lat is None or pending_lon is None:
            continue
        point = (pending_lon, pending_lat)
        if not is_zero_gps_point(point):
            if sample_every <= 1 or record_index % sample_every == 0:
                points.append(point)
            record_index += 1
        pending_lat = None
        pending_lon = None
    return sample_gps_points(points, max_points)


def _parse_exiftool_coordinate(value: str) -> float | None:
    """Parse decimal or DMS ExifTool coordinates with optional hemisphere."""
    dms_match = EXIFTOOL_DMS_COORD_RE.search(value)
    if dms_match:
        degrees = float(dms_match.group("deg"))
        minutes = float(dms_match.group("min"))
        seconds = float(dms_match.group("sec"))
        coordinate = degrees + minutes / 60 + seconds / 3600
        if dms_match.group("hemisphere").upper() in {"S", "W"}:
            coordinate *= -1
        return coordinate
    parts = value.split()
    if not parts:
        return None
    try:
        coordinate = float(parts[0])
    except ValueError:
        return None
    if len(parts) > 1 and parts[1].upper() in {"S", "W"}:
        coordinate *= -1
    return coordinate


__all__ = [
    "parse_exiftool_latlon_lines",
    "parse_insta360_embedded_gps_text",
]


def parse_insta360_timed_gps_text(
    text: str, *, sample_every: int, max_points: int
) -> list[dict[str, Any]]:
    """Keep timestamp-coordinate pairs from complete Insta360 GPS records."""

    samples: list[dict[str, Any]] = []
    timestamp: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    for raw in text.splitlines():
        key, separator, value = raw.partition(":")
        if not separator:
            continue
        key = key.strip().lower()
        value = value.strip()
        if key == "gps date/time":
            timestamp = None
            latitude = longitude = None
            normalized = re.sub(r"^(\d{4}):(\d{2}):(\d{2})", r"\1-\2-\3", value)
            try:
                parsed = datetime.fromisoformat(normalized)
                if parsed.tzinfo is not None:
                    timestamp = parsed.astimezone(timezone.utc).isoformat()
            except ValueError:
                pass
        elif key == "gps latitude":
            latitude = _parse_exiftool_coordinate(value)
        elif key == "gps longitude":
            longitude = _parse_exiftool_coordinate(value)
        if timestamp is not None and latitude is not None and longitude is not None:
            point = coerce_nonzero_gps_point(longitude, latitude)
            if point is not None:
                samples.append({"timestamp": timestamp, "point": list(point)})
            timestamp = None
            latitude = longitude = None
    samples = samples[:: max(1, sample_every)]
    if max_points > 0:
        samples = [samples[i] for i in evenly_spaced_indices(len(samples), max_points)]
    return samples
