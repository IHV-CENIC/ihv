"""Run local ExifTool extraction for embedded GPS and altitude metadata."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import os
from pathlib import Path
import subprocess
from typing import Any

from map.ingestion.embedded_gps import (
    EXPANDED_VIDEO_GPS_EXTENSIONS as _EXPANDED_VIDEO_GPS_EXTENSIONS,
    VIDEO_EXTENSIONS as _VIDEO_EXTENSIONS,
)
from map.ingestion.embedded_gps_exiftool import (
    update_exiftool_gps_metadata_results as _update_exiftool_gps_metadata_results,
)
from scripts.ihv_sorter.gps_exiftool_parsing import (
    parse_insta360_embedded_gps_text as _parse_insta360_embedded_gps_text,
)


def extract_local_embedded_gps_metadata(
    media_path: str | Path,
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Extract embedded GPS points and altitude samples from one local media file.

    Args:
        media_path: Local media file to inspect.
        exiftool_cmd: Optional ExifTool executable override.
        sample_every: Video telemetry sampling cadence.
        max_points: Maximum points returned for the file.
        runner: Optional subprocess runner used by tests or callers needing injection.

    Returns:
        Normalized payload containing ``points``, ``altitudes``, and ``altitude_samples``.
    """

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


def extract_local_embedded_gps_metadata_batch(
    media_paths: Sequence[str | Path],
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Extract embedded GPS points and altitude samples with one ExifTool process.

    Args:
        media_paths: Local media files to inspect.
        exiftool_cmd: Optional ExifTool executable override.
        sample_every: Video telemetry sampling cadence.
        max_points: Maximum points returned per file.
        runner: Optional subprocess runner used by tests or callers needing injection.

    Returns:
        Mapping from each input path string to a normalized extraction payload. Files
        with unavailable or unsuccessful extraction retain empty payloads.
    """

    paths = [Path(path) for path in media_paths]
    results: dict[str, dict[str, Any]] = {
        str(path): {"points": [], "altitudes": [], "altitude_samples": []} for path in paths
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
    if any(path.suffix.lower() in _VIDEO_EXTENSIONS for path in paths):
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
    _update_exiftool_gps_metadata_results(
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
        if path.suffix.lower() not in _EXPANDED_VIDEO_GPS_EXTENSIONS:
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
        points = _parse_insta360_embedded_gps_text(
            completed.stdout,
            sample_every=sample_every,
            max_points=max_points,
        )
        if len(points) > len(payload.get("points") or []):
            payload["points"] = points


__all__ = [
    "extract_local_embedded_gps_metadata",
    "extract_local_embedded_gps_metadata_batch",
]
