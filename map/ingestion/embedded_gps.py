"""Embedded GPS extraction helpers for map ingestion media files."""

from __future__ import annotations

import csv
import hashlib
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
EmbeddedGpsBatchLoader = Callable[
    [str, Sequence[str], str | None, int],
    dict[str, list[tuple[float, float]]],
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


def extract_local_embedded_gps_points_batch(
    media_paths: Sequence[str | Path],
    *,
    exiftool_cmd: str | None = None,
    sample_every: int = 10,
    max_points: int = 500,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, list[tuple[float, float]]]:
    """Extract embedded GPS points for many local files with one ExifTool process."""

    paths = [Path(path) for path in media_paths]
    results: dict[str, list[tuple[float, float]]] = {str(path): [] for path in paths}
    if not paths:
        return results
    command = [
        exiftool_cmd or os.environ.get("MAP_EXIFTOOL_CMD", "exiftool"),
        "-csv",
        "-n",
        "-GPSLatitude",
        "-GPSLongitude",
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
    _parse_exiftool_gps_csv(
        completed.stdout,
        results,
        sample_every=sample_every,
        max_points=max_points,
    )
    return results


def _parse_exiftool_gps_csv(
    output: str,
    results: dict[str, list[tuple[float, float]]],
    *,
    sample_every: int,
    max_points: int,
) -> None:
    """Parse ExifTool CSV output into an existing path-keyed result mapping."""

    row_counts: dict[str, int] = {}
    path_keys = {str(Path(path)): path for path in results}
    for row in csv.DictReader(output.splitlines()):
        source = row.get("SourceFile") or ""
        result_key = results.get(source)
        if result_key is None:
            normalized_source = str(Path(source)) if source else ""
            result_key = results.get(normalized_source)
            source = path_keys.get(normalized_source, source)
        if result_key is None:
            continue
        row_index = row_counts.get(source, 0)
        row_counts[source] = row_index + 1
        if sample_every > 1 and row_index % sample_every != 0:
            continue
        if max_points > 0 and len(result_key) >= max_points:
            continue
        try:
            lat = float(str(row.get("GPSLatitude") or "").strip())
            lon = float(str(row.get("GPSLongitude") or "").strip())
        except ValueError:
            continue
        if abs(lat) > 90 or abs(lon) > 180:
            continue
        if abs(lat) < 1e-9 and abs(lon) < 1e-9:
            continue
        result_key.append((lon, lat))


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


def load_s3_embedded_gps_points_batch(
    bucket: str,
    keys: Sequence[str],
    endpoint_url: str | None,
    max_points: int,
    *,
    sample_every: int = 10,
) -> dict[str, list[tuple[float, float]]]:
    """Download many S3 media objects and batch local ExifTool GPS extraction."""

    results: dict[str, list[tuple[float, float]]] = {key: [] for key in keys}
    if not keys:
        return results
    with tempfile.TemporaryDirectory(prefix="map-embedded-gps-batch-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        range_paths: dict[str, Path] = {}
        full_download_keys: list[str] = []
        for key in keys:
            suffix = Path(key).suffix
            if suffix.lower() not in VIDEO_EXTENSIONS:
                local_path = _s3_batch_local_path(tmp_path, key, "range")
                if _download_s3_image_header_range(bucket, key, endpoint_url, local_path):
                    range_paths[key] = local_path
                    continue
            full_download_keys.append(key)

        range_results = extract_local_embedded_gps_points_batch(
            list(range_paths.values()),
            sample_every=sample_every,
            max_points=max_points,
        )
        for key, local_path in range_paths.items():
            points = range_results.get(str(local_path), [])
            if points:
                results[key] = points
            else:
                full_download_keys.append(key)

        full_paths: dict[str, Path] = {}
        for key in full_download_keys:
            local_path = _s3_batch_local_path(tmp_path, key, "full")
            if _download_s3_object(bucket, key, endpoint_url, local_path):
                full_paths[key] = local_path
        full_results = extract_local_embedded_gps_points_batch(
            list(full_paths.values()),
            sample_every=sample_every,
            max_points=max_points,
        )
        for key, local_path in full_paths.items():
            results[key] = full_results.get(str(local_path), [])
    return results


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
    if not _download_s3_image_header_range(bucket, key, endpoint_url, local_path):
        return []
    return extract_local_embedded_gps_points(
        local_path,
        sample_every=sample_every,
        max_points=max_points,
    )


def _download_s3_image_header_range(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    local_path: Path,
) -> bool:
    """Download a bounded still-image header range from S3."""

    range_bytes = int(
        os.environ.get("MAP_EMBEDDED_GPS_IMAGE_RANGE_BYTES", DEFAULT_IMAGE_HEADER_RANGE_BYTES)
    )
    if range_bytes <= 0:
        return False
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
    return completed.returncode == 0


def _download_s3_object(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    local_path: Path,
) -> bool:
    """Download one full S3 object to a local path."""

    command = _aws_cli_base(endpoint_url)
    command.extend(["s3", "cp", f"s3://{bucket}/{key}", str(local_path)])
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    return completed.returncode == 0


def _s3_batch_local_path(tmp_dir: Path, key: str, label: str) -> Path:
    """Return a unique local path for one batched S3 download."""

    suffix = Path(key).suffix or ".media"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return tmp_dir / f"{digest}-{label}{suffix}"


def media_supports_embedded_gps(extension: str) -> bool:
    """Return whether a media extension should be sampled for embedded GPS."""

    return extension.lower() in EMBEDDED_GPS_MEDIA_EXTENSIONS
