"""Embedded GPS extraction helpers for map ingestion media files."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

from map.ingestion.s3_inventory import _aws_cli_base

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
DEFAULT_IMAGE_HEADER_RANGE_BYTES = 4 * 1024 * 1024

EmbeddedGpsLoader = Callable[[str, str, str | None, int], list[tuple[float, float]]]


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


def embedded_gps_summary(
    points: Sequence[tuple[float, float]],
    *,
    parsed: bool,
    reason: str | None = None,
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
    if reason is not None:
        summary["reason"] = reason
    return summary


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


def load_s3_embedded_gps_points(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_points: int,
    *,
    sample_every: int = 10,
) -> list[tuple[float, float]]:
    """Download one S3 media object to a temp file and extract embedded GPS points."""

    suffix = Path(key).suffix
    with tempfile.TemporaryDirectory(prefix="map-embedded-gps-") as tmp_dir:
        local_path = Path(tmp_dir) / f"media{suffix}"
        if suffix.lower() not in VIDEO_EXTENSIONS:
            range_points = _load_s3_image_header_gps_points(
                bucket,
                key,
                endpoint_url,
                Path(tmp_dir) / f"media-range{suffix}",
                sample_every=sample_every,
                max_points=max_points,
            )
            if range_points:
                return range_points
        command = _aws_cli_base(endpoint_url)
        command.extend(["s3", "cp", f"s3://{bucket}/{key}", str(local_path)])
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            return []
        return extract_local_embedded_gps_points(
            local_path,
            sample_every=sample_every,
            max_points=max_points,
        )


def _load_s3_image_header_gps_points(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    local_path: Path,
    *,
    sample_every: int,
    max_points: int,
) -> list[tuple[float, float]]:
    """Try extracting still-image GPS from a bounded S3 header range."""

    range_bytes = int(
        os.environ.get("MAP_EMBEDDED_GPS_IMAGE_RANGE_BYTES", DEFAULT_IMAGE_HEADER_RANGE_BYTES)
    )
    if range_bytes <= 0:
        return []
    command = _aws_cli_base(endpoint_url)
    command.extend(
        [
            "s3api",
            "get-object",
            "--bucket",
            bucket,
            "--key",
            key,
            "--range",
            f"bytes=0-{range_bytes - 1}",
            str(local_path),
        ]
    )
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        return []
    return extract_local_embedded_gps_points(
        local_path,
        sample_every=sample_every,
        max_points=max_points,
    )


def media_supports_embedded_gps(extension: str) -> bool:
    """Return whether a media extension should be sampled for embedded GPS."""

    return extension.lower() in EMBEDDED_GPS_MEDIA_EXTENSIONS
