"""Embedded GPS extraction helpers for map ingestion media files."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import os
from pathlib import Path
import subprocess
from typing import Any

from map.ingestion.altitude_metadata import (
    altitude_summary,
    altitude_summary_from_samples,
    coerce_altitudes_m,
    coerce_altitude_samples,
)
from map.ingestion.embedded_gps_exiftool import (
    parse_exiftool_gps_output,
    parse_insta360_embedded_gps_text,
    update_exiftool_gps_metadata_results,
)

VIDEO_EXTENSIONS = frozenset({".avi", ".insv", ".lrf", ".lrv", ".m4v", ".mkv", ".mov", ".mp4"})
EXPANDED_VIDEO_GPS_EXTENSIONS = frozenset({".insv"})
EMBEDDED_GPS_MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | frozenset(
    {
        ".dng",
        ".jpeg",
        ".jpg",
        ".tif",
        ".tiff",
    }
)

EmbeddedGpsResult = Mapping[str, Any] | Sequence[tuple[float, float]]
EmbeddedGpsLoader = Callable[[str, str, str | None, int], EmbeddedGpsResult]
EmbeddedGpsBatchLoader = Callable[
    [str, Sequence[str], str | None, int],
    dict[str, EmbeddedGpsResult],
]

def normalize_embedded_gps_result(result: EmbeddedGpsResult | None) -> dict[str, Any]:
    """Normalize legacy point lists or rich loader payloads into one shape."""

    if result is None:
        return {"points": [], "altitudes": [], "altitude_samples": []}
    if isinstance(result, Mapping):
        return {
            "points": _coerce_gps_points(result.get("points") or []),
            "altitudes": coerce_altitudes_m(result.get("altitudes") or []),
            "altitude_samples": coerce_altitude_samples(
                result.get("altitude_samples") or []
            ),
        }
    return {"points": _coerce_gps_points(result), "altitudes": [], "altitude_samples": []}


def embedded_gps_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
    altitudes: Sequence[float] | None = None,
    altitude_samples: Sequence[Any] | None = None,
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
    if altitude_samples:
        summary.update(altitude_summary_from_samples(altitude_samples))
    else:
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
    return dict(
        results.get(str(path), {"points": [], "altitudes": [], "altitude_samples": []})
    )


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
        str(path): {"points": [], "altitudes": [], "altitude_samples": []}
        for path in paths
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
    update_exiftool_gps_metadata_results(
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
        if path.suffix.lower() not in EXPANDED_VIDEO_GPS_EXTENSIONS:
            continue
        payload = results.get(str(path))
        if payload is None:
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
        if len(points) > len(payload.get("points") or []):
            payload["points"] = points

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
