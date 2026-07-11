"""S3 media loading helpers for embedded GPS extraction.

Local extraction is owned by :mod:`map.ingestion.embedded_gps_local`; this module owns only the
S3 download and range-read workflow.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

from map.ingestion import embedded_gps as _embedded_gps
from map.ingestion import embedded_gps_local as _embedded_gps_local
from map.ingestion.s3_inventory import _aws_cli_base

DEFAULT_IMAGE_HEADER_RANGE_BYTES = 4 * 1024 * 1024


def load_s3_embedded_gps_points(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_points: int,
    *,
    sample_every: int = 10,
) -> list[tuple[float, float]]:
    """Download one S3 media object to a temp file and extract embedded GPS points."""

    return list(
        load_s3_embedded_gps_metadata(
            bucket,
            key,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        ).get("points")
        or []
    )


def load_s3_embedded_gps_metadata(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_points: int,
    *,
    sample_every: int = 10,
) -> dict[str, Any]:
    """Download one S3 media object and extract GPS points plus altitude samples."""

    suffix = Path(key).suffix
    with tempfile.TemporaryDirectory(prefix="map-embedded-gps-") as tmp_dir:
        local_path = Path(tmp_dir) / f"media{suffix}"
        if suffix.lower() not in _embedded_gps.VIDEO_EXTENSIONS:
            range_metadata = _load_s3_image_header_gps_metadata(
                bucket,
                key,
                endpoint_url,
                Path(tmp_dir) / f"media-range{suffix}",
                sample_every=sample_every,
                max_points=max_points,
            )
            if _has_embedded_gps_metadata(range_metadata):
                return range_metadata
        if not _download_s3_object(bucket, key, endpoint_url, local_path):
            return {"points": [], "altitudes": [], "altitude_samples": []}
        return _embedded_gps_local.extract_local_embedded_gps_metadata(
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

    return {
        key: list(payload.get("points") or [])
        for key, payload in load_s3_embedded_gps_metadata_batch(
            bucket,
            keys,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        ).items()
    }


def load_s3_embedded_gps_metadata_batch(
    bucket: str,
    keys: Sequence[str],
    endpoint_url: str | None,
    max_points: int,
    *,
    sample_every: int = 10,
) -> dict[str, dict[str, Any]]:
    """Download many S3 media objects and batch local GPS/altitude extraction."""

    results: dict[str, dict[str, Any]] = {
        key: {"points": [], "altitudes": [], "altitude_samples": []} for key in keys
    }
    if not keys:
        return results
    with tempfile.TemporaryDirectory(prefix="map-embedded-gps-batch-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        range_paths: dict[str, Path] = {}
        full_download_keys: list[str] = []
        for key in keys:
            suffix = Path(key).suffix
            if suffix.lower() not in _embedded_gps.VIDEO_EXTENSIONS:
                local_path = _s3_batch_local_path(tmp_path, key, "range")
                if _download_s3_image_header_range(bucket, key, endpoint_url, local_path):
                    range_paths[key] = local_path
                    continue
            full_download_keys.append(key)

        range_results = _embedded_gps_local.extract_local_embedded_gps_metadata_batch(
            list(range_paths.values()),
            sample_every=sample_every,
            max_points=max_points,
        )
        for key, local_path in range_paths.items():
            metadata = range_results.get(
                str(local_path),
                {"points": [], "altitudes": [], "altitude_samples": []},
            )
            if _has_embedded_gps_metadata(metadata):
                results[key] = metadata
            else:
                full_download_keys.append(key)

        full_paths: dict[str, Path] = {}
        for key in full_download_keys:
            local_path = _s3_batch_local_path(tmp_path, key, "full")
            if _download_s3_object(bucket, key, endpoint_url, local_path):
                full_paths[key] = local_path
        full_results = _embedded_gps_local.extract_local_embedded_gps_metadata_batch(
            list(full_paths.values()),
            sample_every=sample_every,
            max_points=max_points,
        )
        for key, local_path in full_paths.items():
            results[key] = full_results.get(
                str(local_path),
                {"points": [], "altitudes": [], "altitude_samples": []},
            )
    return results


def _load_s3_image_header_gps_metadata(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    local_path: Path,
    *,
    sample_every: int,
    max_points: int,
) -> dict[str, Any]:
    """Try extracting still-image GPS and altitude from a bounded S3 header range."""

    range_bytes = int(
        os.environ.get("MAP_EMBEDDED_GPS_IMAGE_RANGE_BYTES", DEFAULT_IMAGE_HEADER_RANGE_BYTES)
    )
    if range_bytes <= 0:
        return {"points": [], "altitudes": [], "altitude_samples": []}
    if not _download_s3_image_header_range(bucket, key, endpoint_url, local_path):
        return {"points": [], "altitudes": [], "altitude_samples": []}
    return _embedded_gps_local.extract_local_embedded_gps_metadata(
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


def _has_embedded_gps_metadata(metadata: Mapping[str, Any]) -> bool:
    """Return whether a metadata payload contains GPS points or altitude samples."""

    return bool(metadata.get("points") or metadata.get("altitudes"))


def _s3_batch_local_path(tmp_dir: Path, key: str, label: str) -> Path:
    """Return a unique local path for one batched S3 download."""

    suffix = Path(key).suffix or ".media"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return tmp_dir / f"{digest}-{label}{suffix}"


__all__ = [
    "load_s3_embedded_gps_metadata",
    "load_s3_embedded_gps_metadata_batch",
    "load_s3_embedded_gps_points",
    "load_s3_embedded_gps_points_batch",
]
