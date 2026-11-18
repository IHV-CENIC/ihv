"""Read Insta360 GPS trailers without transferring the encoded video frames.

Sparse staging preserves the original offsets expected by ExifTool. Only GPS fields
validated against full-file extraction are returned; container metadata needs the full file.
"""

from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import struct
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from ingestion.media.embedded_gps_local import extract_local_embedded_gps_metadata
from storage.s3.s3_client import S3ClientRuntime, build_s3_client

_FOOTER_BYTES = 78
_MAGIC = b"8db42d694ccc418790edff439fe026bf"
_MAX_TRAILER_BYTES = 256 * 1024 * 1024
_HEAD_BYTES = 1024 * 1024
_TAIL_PADDING_BYTES = 4 * 1024 * 1024


def load_insv_range_metadata(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    local_path: Path,
    *,
    sample_every: int,
    max_points: int,
) -> dict[str, Any] | None:
    """Extract GPS from an identity-checked Insta360 trailer, or request full fallback.

    Args:
        bucket: Source bucket.
        key: Source INSV object key.
        endpoint_url: Optional S3-compatible endpoint.
        local_path: Disposable sparse staging path owned by the caller.
        sample_every: GPS sampling cadence.
        max_points: Maximum retained GPS points, or zero for all points.

    Returns:
        Verified GPS fields, or ``None`` for an unsupported trailer or absent GPS.

    Raises:
        RuntimeError: If transport, range completeness, or source identity checks fail.
        OSError: If local staging fails.
    """
    runtime = S3ClientRuntime(
        endpoint_url=endpoint_url or os.environ.get("S3_ENDPOINT_URL"),
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
        connect_timeout=10,
        read_timeout=120,
    )
    try:
        with closing(build_s3_client(runtime)) as client:
            before = client.head_object(Bucket=bucket, Key=key)
            size = int(before["ContentLength"])
            if size < _FOOTER_BYTES:
                return None
            etag = before["ETag"]

            def read_range(start: int, end: int) -> bytes:
                """Read exactly one byte interval from the pinned object version."""
                response = client.get_object(
                    Bucket=bucket, Key=key, IfMatch=etag, Range=f"bytes={start}-{end}"
                )
                with closing(response["Body"]) as body:
                    data = body.read(end - start + 2)
                if (
                    response.get("ContentRange") != f"bytes {start}-{end}/{size}"
                    or response.get("ETag") != etag
                    or len(data) != end - start + 1
                ):
                    raise RuntimeError(f"Incomplete or changed INSV range: {key}")
                return data

            footer = read_range(size - _FOOTER_BYTES, size - 1)
            if footer[-len(_MAGIC) :] != _MAGIC:
                return None
            trailer_size = struct.unpack_from("<I", footer, 38)[0]
            if not _FOOTER_BYTES <= trailer_size <= min(size, _MAX_TRAILER_BYTES):
                return None
            tail_start = max(0, size - trailer_size - _TAIL_PADDING_BYTES)
            with local_path.open("wb") as staged:
                staged.truncate(size)
                staged.write(read_range(0, min(size, _HEAD_BYTES) - 1))
                staged.seek(tail_start)
                staged.write(read_range(tail_start, size - 1))
            metadata = extract_local_embedded_gps_metadata(
                local_path, sample_every=sample_every, max_points=max_points
            )
            after = client.head_object(Bucket=bucket, Key=key)
            if any(
                before[field] != after[field]
                for field in ("ETag", "ContentLength", "LastModified")
            ):
                raise RuntimeError(f"INSV object changed during extraction: {key}")
            if not metadata.get("points"):
                return None
            return {
                name: value
                for name, value in metadata.items()
                if name in {"points", "gps_samples", "altitude_samples"}
            }
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {
            "InvalidRange",
            "NotImplemented",
            "416",
            "501",
        }:
            return None
        raise RuntimeError(f"INSV range request failed: {key}") from exc
    except BotoCoreError as exc:
        raise RuntimeError(f"INSV range transport failed: {key}") from exc


__all__ = ["load_insv_range_metadata"]
