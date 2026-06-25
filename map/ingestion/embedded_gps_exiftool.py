"""ExifTool output parsers for embedded GPS media metadata."""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path
import re
from typing import Any

from map.ingestion.altitude_metadata import coerce_altitude_m

DMS_COORD_RE = re.compile(
    r"""
    (?P<deg>\d+(?:\.\d+)?)\s*deg\s+
    (?P<min>\d+(?:\.\d+)?)'\s+
    (?P<sec>\d+(?:\.\d+)?)"?\s*
    (?P<hemisphere>[NSEW])
    """,
    re.IGNORECASE | re.VERBOSE,
)


def parse_exiftool_gps_output(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> list[tuple[float, float]]:
    """Parse ``exiftool`` latitude/longitude CSV lines into ``(lon, lat)`` points."""

    points: list[tuple[float, float]] = []
    record_index = 0
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or "," not in line:
            continue
        lat_text, lon_text = line.split(",", 1)
        try:
            lat = float(lat_text.strip())
            lon = float(lon_text.strip())
        except ValueError:
            continue
        if abs(lat) > 90 or abs(lon) > 180:
            continue
        if abs(lat) < 1e-9 and abs(lon) < 1e-9:
            continue
        if sample_every <= 1 or record_index % sample_every == 0:
            points.append((lon, lat))
        record_index += 1
    return _sample_gps_points(points, max_points)


def parse_exiftool_gps_metadata_csv(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> dict[str, dict[str, list[tuple[float, float]] | list[float]]]:
    """Parse ExifTool CSV output into source-file GPS and altitude samples."""

    results: dict[str, dict[str, list[tuple[float, float]] | list[float]]] = {}
    update_exiftool_gps_metadata_results(
        output,
        results,
        sample_every=sample_every,
        max_points=max_points,
    )
    return results


def update_exiftool_gps_metadata_results(
    output: str,
    results: dict[str, dict[str, Any]],
    *,
    sample_every: int,
    max_points: int,
) -> None:
    """Parse ExifTool CSV output into existing path-keyed metadata payloads."""

    row_counts: dict[str, int] = {}
    path_keys = {str(Path(path)): path for path in results}
    for row in csv.DictReader(output.splitlines()):
        source = row.get("SourceFile") or ""
        result_source = source
        result_payload = results.get(source)
        if result_payload is None:
            normalized_source = str(Path(source)) if source else ""
            result_payload = results.get(normalized_source)
            result_source = path_keys.get(normalized_source, source)
        if result_payload is None:
            if not source:
                continue
            result_payload = {"points": [], "altitudes": []}
            results[source] = result_payload
            result_source = source
        row_index = row_counts.get(result_source, 0)
        row_counts[result_source] = row_index + 1
        if sample_every > 1 and row_index % sample_every != 0:
            continue
        altitude = _row_altitude(row)
        if altitude is not None:
            result_payload.setdefault("altitudes", []).append(altitude)
        points = result_payload.setdefault("points", [])
        point = _row_gps_point(row)
        if point is not None:
            points.append(point)
    for result_payload in results.values():
        points = result_payload.get("points")
        if isinstance(points, list):
            result_payload["points"] = _sample_gps_points(points, max_points)


def parse_insta360_embedded_gps_text(
    text: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> list[tuple[float, float]]:
    """Parse expanded ExifTool Insta360 GPS telemetry blocks."""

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
        if not (abs(pending_lat) < 1e-9 and abs(pending_lon) < 1e-9):
            if sample_every <= 1 or record_index % sample_every == 0:
                points.append((pending_lon, pending_lat))
            record_index += 1
        pending_lat = None
        pending_lon = None
    return _sample_gps_points(points, max_points)


def _sample_gps_points(
    points: Sequence[tuple[float, float]],
    max_points: int,
) -> list[tuple[float, float]]:
    """Return an evenly spaced point sample while preserving the endpoints."""

    if max_points <= 0 or len(points) <= max_points:
        return list(points)
    if max_points == 1:
        return [points[0]]
    last_index = len(points) - 1
    return [
        points[round(index * last_index / (max_points - 1))]
        for index in range(max_points)
    ]


def _parse_exiftool_coordinate(value: str) -> float | None:
    """Parse decimal or DMS ExifTool coordinates with optional hemisphere."""

    dms_match = DMS_COORD_RE.search(value)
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


def _row_gps_point(row: Mapping[str, Any]) -> tuple[float, float] | None:
    """Return one valid ``(lon, lat)`` point from an ExifTool CSV row."""

    try:
        lat = float(str(row.get("GPSLatitude") or "").strip())
        lon = float(str(row.get("GPSLongitude") or "").strip())
    except ValueError:
        return None
    if abs(lat) > 90 or abs(lon) > 180:
        return None
    if abs(lat) < 1e-9 and abs(lon) < 1e-9:
        return None
    return (lon, lat)


def _row_altitude(row: Mapping[str, Any]) -> float | None:
    """Return the preferred altitude from an ExifTool CSV row."""

    for key in ("RelativeAltitude", "GPSAltitude", "AbsoluteAltitude"):
        altitude = coerce_altitude_m(row.get(key))
        if altitude is not None:
            return altitude
    return None
