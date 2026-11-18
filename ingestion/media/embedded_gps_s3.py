"""S3 media loading helpers for embedded GPS extraction.

Local extraction is owned by :mod:`ingestion.media.embedded_gps_local`; this module owns only
the
S3 download and range-read workflow.
"""

from __future__ import annotations

import hashlib
from contextlib import closing
from functools import lru_cache
from collections.abc import Mapping, Sequence
import os
import shutil
from pathlib import Path
import tempfile
from typing import Any, TYPE_CHECKING

from storage.s3.s3_client import S3ClientRuntime as _S3ClientRuntime
from storage.s3.s3_client import build_s3_client as _build_s3_client

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

import ingestion.media.embedded_gps as _embedded_gps
import ingestion.media.embedded_gps_local as _embedded_gps_local
from ingestion.media.embedded_gps_insv_range import (
    load_insv_range_metadata as _load_insv_range_metadata,
)
import storage.s3.s3_cli as _s3_cli
from storage.s3.s3_uri import s3_uri as _s3_uri

DEFAULT_IMAGE_HEADER_RANGE_BYTES = 4 * 1024 * 1024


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
        if suffix.lower() == ".insv":
            range_metadata = _load_insv_range_metadata(
                bucket,
                key,
                endpoint_url,
                local_path,
                sample_every=sample_every,
                max_points=max_points,
            )
            if range_metadata is not None:
                return range_metadata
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
        _download_s3_object(bucket, key, endpoint_url, local_path)
        return _embedded_gps_local.extract_local_embedded_gps_metadata(
            local_path,
            sample_every=sample_every,
            max_points=max_points,
        )


def load_s3_embedded_gps_metadata_batch(
    bucket: str,
    keys: Sequence[str],
    endpoint_url: str | None,
    max_points: int,
    *,
    sample_every: int = 10,
) -> dict[str, dict[str, Any]]:
    """Download many S3 media objects and batch local GPS/altitude extraction.

    Images are tried first from a header range, which is far smaller than the whole
    object. INSV videos use GPS trailer ranges. Unsupported layouts and empty range
    results fall back to a full download. Videos are staged one at a time.

    Args:
        bucket: S3 bucket holding the media objects.
        keys: Object keys to read, which may be empty.
        endpoint_url: Optional S3 endpoint override.
        max_points: Maximum track points to keep per object.
        sample_every: Keep one track point out of this many.

    Returns:
        GPS points and altitude samples for every requested key. A key that yielded
        nothing keeps the empty metadata shape.
    """

    results: dict[str, dict[str, Any]] = {key: _empty_gps_metadata() for key in keys}
    if not keys:
        return results
    image_keys = [
        key for key in keys if Path(key).suffix.lower() not in _embedded_gps.VIDEO_EXTENSIONS
    ]
    with tempfile.TemporaryDirectory(prefix="map-embedded-gps-batch-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        range_paths, full_download_keys = _staged_header_ranges(
            bucket, image_keys, endpoint_url, tmp_path
        )
        range_results = _extract_batch(
            range_paths,
            sample_every=sample_every,
            max_points=max_points,
        )
        for key, metadata in range_results.items():
            if _has_embedded_gps_metadata(metadata):
                results[key] = metadata
            else:
                full_download_keys.append(key)

        full_paths = _staged_full_objects(bucket, full_download_keys, endpoint_url, tmp_path)
        results.update(
            _extract_batch(full_paths, sample_every=sample_every, max_points=max_points)
        )
    # Keep video staging bounded to one object, including full-file fallbacks.
    for key in keys:
        if Path(key).suffix.lower() in _embedded_gps.VIDEO_EXTENSIONS:
            results[key] = load_s3_embedded_gps_metadata(
                bucket, key, endpoint_url, max_points, sample_every=sample_every
            )
    return results


def _staged_header_ranges(
    bucket: str,
    keys: Sequence[str],
    endpoint_url: str | None,
    tmp_path: Path,
) -> tuple[dict[str, Path], list[str]]:
    """Stage a header range for every image, and name the keys that need the object.

    Image range requests can be refused and then require a full download.

    Args:
        bucket: S3 bucket holding the media objects.
        keys: Object keys to read.
        endpoint_url: Optional S3 endpoint override.
        tmp_path: Directory holding the staged downloads.

    Returns:
        Staged header-range paths keyed by object key, and the keys still needing a
        full download, in request order.
    """

    range_paths: dict[str, Path] = {}
    full_download_keys: list[str] = []
    for key in keys:
        if Path(key).suffix.lower() in _embedded_gps.VIDEO_EXTENSIONS:
            full_download_keys.append(key)
            continue
        local_path = _s3_batch_local_path(tmp_path, key, "range")
        if _download_s3_image_header_range(bucket, key, endpoint_url, local_path):
            range_paths[key] = local_path
        else:
            full_download_keys.append(key)
    return range_paths, full_download_keys


def _staged_full_objects(
    bucket: str,
    keys: Sequence[str],
    endpoint_url: str | None,
    tmp_path: Path,
) -> dict[str, Path]:
    """Stage each remaining object in full, raising when a download fails.

    Args:
        bucket: S3 bucket holding the media objects.
        keys: Object keys still needing a full download.
        endpoint_url: Optional S3 endpoint override.
        tmp_path: Directory holding the staged downloads.

    Returns:
        Staged object paths keyed by object key.
    """

    full_paths: dict[str, Path] = {}
    for key in keys:
        local_path = _s3_batch_local_path(tmp_path, key, "full")
        _download_s3_object(bucket, key, endpoint_url, local_path)
        full_paths[key] = local_path
    return full_paths


def _extract_batch(
    staged_paths: Mapping[str, Path],
    *,
    sample_every: int,
    max_points: int,
) -> dict[str, dict[str, Any]]:
    """Extract one batch of staged files and key the results by object key.

    Args:
        staged_paths: Staged local paths keyed by object key.
        sample_every: Keep one track point out of this many.
        max_points: Maximum track points to keep per object.

    Returns:
        Metadata for every staged key. A file the extractor skipped keeps the empty
        metadata shape.
    """

    if not staged_paths:
        return {}
    extracted = _embedded_gps_local.extract_local_embedded_gps_metadata_batch(
        list(staged_paths.values()),
        sample_every=sample_every,
        max_points=max_points,
    )
    return {
        key: extracted.get(str(local_path), _empty_gps_metadata())
        for key, local_path in staged_paths.items()
    }


def _empty_gps_metadata() -> dict[str, Any]:
    """Return the metadata shape used when an object yields no GPS."""

    return {"points": [], "altitude_samples": []}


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
        return _empty_gps_metadata()
    if not _download_s3_image_header_range(bucket, key, endpoint_url, local_path):
        return _empty_gps_metadata()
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
    from botocore.exceptions import BotoCoreError, ClientError

    client = _configured_image_client(endpoint_url)
    try:
        response = client.get_object(
            Bucket=bucket, Key=key, Range=f"bytes=0-{range_bytes - 1}"
        )
        with closing(response["Body"]) as body:
            content = body.read(range_bytes)
            if len(content) != min(range_bytes, response["ContentLength"]):
                return False
            local_path.write_bytes(content)
    except (BotoCoreError, ClientError):
        return False
    return True


@lru_cache(maxsize=8)
def _image_client(endpoint_url: str | None, region_name: str) -> S3Client:
    """Reuse image-read connections within one extraction process."""

    return _build_s3_client(
        _S3ClientRuntime(
            endpoint_url=endpoint_url,
            region_name=region_name,
            connect_timeout=10,
            read_timeout=120,
            addressing_style="path",
        )
    )


def _configured_image_client(endpoint_url: str | None) -> S3Client:
    """Resolve image-read defaults before using the endpoint and region cache key."""

    return _image_client(
        endpoint_url or os.environ.get("S3_ENDPOINT_URL"),
        os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
    )


def _download_s3_object(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    local_path: Path,
) -> None:
    """Download one full S3 object to a local path."""

    if Path(key).suffix.lower() not in _embedded_gps.VIDEO_EXTENSIONS:
        from botocore.exceptions import BotoCoreError, ClientError

        client = _configured_image_client(endpoint_url)
        try:
            response = client.get_object(Bucket=bucket, Key=key)
            with closing(response["Body"]) as body, local_path.open("wb") as staged:
                shutil.copyfileobj(body, staged, length=1024 * 1024)
        except (BotoCoreError, ClientError) as exc:
            raise RuntimeError(f"Full media download failed: {key}") from exc
        return
    command = _s3_cli.aws_cli_base(endpoint_url)
    command.extend(["s3", "cp", _s3_uri(bucket, key), str(local_path)])
    completed = _s3_cli.run_aws_cli(command)
    if completed.returncode != 0:
        raise RuntimeError(f"Full media download failed: {key}")


def _has_embedded_gps_metadata(metadata: Mapping[str, Any]) -> bool:
    """Return whether a metadata payload contains GPS points or altitude samples."""

    return bool(metadata.get("points") or metadata.get("altitude_samples"))


def _s3_batch_local_path(tmp_dir: Path, key: str, label: str) -> Path:
    """Return a unique local path for one batched S3 download."""

    suffix = Path(key).suffix or ".media"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return tmp_dir / f"{digest}-{label}{suffix}"


__all__ = [
    "load_s3_embedded_gps_metadata",
    "load_s3_embedded_gps_metadata_batch",
]
