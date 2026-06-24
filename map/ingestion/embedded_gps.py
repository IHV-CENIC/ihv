"""Embedded GPS extraction helpers for map ingestion media files."""

from __future__ import annotations

import csv
from collections.abc import Callable, Mapping, Sequence
import os
from pathlib import Path
import re
import subprocess
from typing import Any

from map.ingestion.altitude_metadata import (
    altitude_summary,
    coerce_altitude_m,
    coerce_altitudes_m,
)

VIDEO_EXTENSIONS = frozenset({".avi", ".insv", ".lrf", ".lrv", ".m4v", ".mkv", ".mov", ".mp4"})
EMBEDDED_GPS_MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | frozenset(
    {
        ".dng",
        ".jpeg",
        ".jpg",
        ".tif",
        ".tiff",
    }
)
DMS_COORD_RE = re.compile(
    r"""
    (?P<deg>\d+(?:\.\d+)?)\s*deg\s+
    (?P<min>\d+(?:\.\d+)?)'\s+
    (?P<sec>\d+(?:\.\d+)?)"?\s*
    (?P<hemisphere>[NSEW])
    """,
    re.IGNORECASE | re.VERBOSE,
)

EmbeddedGpsResult = Mapping[str, Any] | Sequence[tuple[float, float]]
EmbeddedGpsLoader = Callable[[str, str, str | None, int], EmbeddedGpsResult]
EmbeddedGpsBatchLoader = Callable[
    [str, Sequence[str], str | None, int],
    dict[str, EmbeddedGpsResult],
]


def parse_exiftool_gps_output(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> list[tuple[float, float]]:
    """Parse ``exiftool`` latitude/longitude CSV lines into ``(lon, lat)`` points."""

    points: list[tuple[float, float]] = []
    for index, raw_line in enumerate(output.splitlines()):
        if sample_every > 1 and index % sample_every != 0:
            continue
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
        points.append((lon, lat))
        if max_points > 0 and len(points) >= max_points:
            break
    return points


def parse_exiftool_gps_metadata_csv(
    output: str,
    *,
    sample_every: int = 1,
    max_points: int = 0,
) -> dict[str, dict[str, list[tuple[float, float]] | list[float]]]:
    """Parse ExifTool CSV output into source-file GPS and altitude samples."""

    results: dict[str, dict[str, list[tuple[float, float]] | list[float]]] = {}
    _parse_exiftool_gps_metadata_csv(
        output,
        results,
        sample_every=sample_every,
        max_points=max_points,
    )
    return results


def normalize_embedded_gps_result(result: EmbeddedGpsResult | None) -> dict[str, Any]:
    """Normalize legacy point lists or rich loader payloads into one shape."""

    if result is None:
        return {"points": [], "altitudes": []}
    if isinstance(result, Mapping):
        return {
            "points": _coerce_gps_points(result.get("points") or []),
            "altitudes": coerce_altitudes_m(result.get("altitudes") or []),
        }
    return {"points": _coerce_gps_points(result), "altitudes": []}


def embedded_gps_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
    altitudes: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Serialize embedded GPS extraction metadata for a media object."""

    summary: dict[str, Any] = {
        "parsed": parsed,
        "point_count": len(points),
        "first_point": list(points[0]) if points else None,
        "last_point": list(points[-1]) if points else None,
    }
    if points:
        summary["points"] = [list(point) for point in points]
    summary.update(altitude_summary(altitudes))
    if reason is not None:
        summary["reason"] = reason
    return summary


def extract_local_embedded_gps_metadata(
    media_path: str | Path,
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Extract embedded GPS points and altitude samples from one local media file."""

    path = Path(media_path)
    results = extract_local_embedded_gps_metadata_batch(
        [path],
        exiftool_cmd=exiftool_cmd,
        sample_every=sample_every,
        max_points=max_points,
        runner=runner,
    )
    return dict(results.get(str(path), {"points": [], "altitudes": []}))


def extract_local_embedded_gps_points(
    media_path: str | Path,
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> list[tuple[float, float]]:
    """Extract embedded GPS points from one local media file with ``exiftool``."""

    path = Path(media_path)
    if runner is None:
        try:
            from ihv_sorter.gps_exiftool import exiftool_points
        except ModuleNotFoundError:
            pass
        else:
            return exiftool_points(
                exiftool_cmd or os.environ.get("MAP_EXIFTOOL_CMD", "exiftool"),
                path,
                sample_every=sample_every,
                max_points=max_points,
            )

    command = [
        exiftool_cmd or os.environ.get("MAP_EXIFTOOL_CMD", "exiftool"),
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-p",
        "$GPSLatitude,$GPSLongitude",
    ]
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        command.insert(1, "-ee")
    command.append(str(path))
    try:
        completed = (runner or subprocess.run)(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return []
    if completed.returncode not in (0, 1):
        return []
    return parse_exiftool_gps_output(
        completed.stdout,
        sample_every=sample_every,
        max_points=max_points,
    )


def extract_local_embedded_gps_points_batch(
    media_paths: Sequence[str | Path],
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, list[tuple[float, float]]]:
    """Extract embedded GPS points for many local files with one ExifTool process."""

    metadata = extract_local_embedded_gps_metadata_batch(
        media_paths,
        exiftool_cmd=exiftool_cmd,
        sample_every=sample_every,
        max_points=max_points,
        runner=runner,
    )
    return {
        source: list(payload.get("points") or [])
        for source, payload in metadata.items()
    }


def extract_local_embedded_gps_metadata_batch(
    media_paths: Sequence[str | Path],
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Extract embedded GPS points and altitude samples with one ExifTool process."""

    paths = [Path(path) for path in media_paths]
    results: dict[str, dict[str, Any]] = {
        str(path): {"points": [], "altitudes": []} for path in paths
    }
    if not paths:
        return results
    command = [
        exiftool_cmd or os.environ.get("MAP_EXIFTOOL_CMD", "exiftool"),
        "-csv",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
        "-GPSAltitude",
        "-AbsoluteAltitude",
        "-RelativeAltitude",
    ]
    if any(path.suffix.lower() in VIDEO_EXTENSIONS for path in paths):
        command.insert(1, "-ee")
    command.extend(str(path) for path in paths)
    try:
        completed = (runner or subprocess.run)(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return results
    if completed.returncode not in (0, 1):
        return results
    _parse_exiftool_gps_metadata_csv(
        completed.stdout,
        results,
        sample_every=sample_every,
        max_points=max_points,
    )
    _extract_expanded_video_gps_metadata(
        paths,
        results,
        exiftool_cmd=exiftool_cmd,
        sample_every=sample_every,
        max_points=max_points,
        runner=runner,
    )
    return results


def _parse_exiftool_gps_metadata_csv(
    output: str,
    results: dict[str, dict[str, Any]],
    *,
    sample_every: int,
    max_points: int,
) -> None:
    """Parse ExifTool CSV output into path-keyed GPS and altitude payloads."""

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
        if max_points > 0 and len(points) >= max_points:
            continue
        point = _row_gps_point(row)
        if point is not None:
            points.append(point)


def _extract_expanded_video_gps_metadata(
    paths: Sequence[Path],
    results: dict[str, dict[str, Any]],
    *,
    exiftool_cmd: str | None,
    sample_every: int,
    max_points: int,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None,
) -> None:
    """Parse expanded ExifTool video telemetry when standard CSV fields are empty."""

    command_base = [
        exiftool_cmd or os.environ.get("MAP_EXIFTOOL_CMD", "exiftool"),
        "-ee",
    ]
    for path in paths:
        if path.suffix.lower() not in VIDEO_EXTENSIONS:
            continue
        payload = results.get(str(path))
        if payload is None or payload.get("points"):
            continue
        command = [*command_base, str(path)]
        try:
            completed = (runner or subprocess.run)(
                command,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError:
            continue
        if completed.returncode not in (0, 1):
            continue
        points = parse_insta360_embedded_gps_text(
            completed.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        if points:
            payload["points"] = points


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
                if max_points > 0 and len(points) >= max_points:
                    break
            record_index += 1
        pending_lat = None
        pending_lon = None
    return points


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


def _coerce_gps_points(points: Any) -> list[tuple[float, float]]:
    """Return valid ``(lon, lat)`` pairs from a legacy payload."""

    coerced: list[tuple[float, float]] = []
    if not isinstance(points, Sequence) or isinstance(points, (str, bytes)):
        return coerced
    for point in points:
        if not isinstance(point, Sequence) or len(point) < 2:
            continue
        try:
            lon = float(point[0])
            lat = float(point[1])
        except (TypeError, ValueError):
            continue
        if abs(lat) > 90 or abs(lon) > 180:
            continue
        if abs(lat) < 1e-9 and abs(lon) < 1e-9:
            continue
        coerced.append((lon, lat))
    return coerced


def media_supports_embedded_gps(extension: str) -> bool:
    """Return whether a media extension should be sampled for embedded GPS."""

    return extension.lower() in EMBEDDED_GPS_MEDIA_EXTENSIONS
