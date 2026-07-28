"""Own normalized S3 URI classification, construction, and parsing for map-ingestion callers.

Report, scanner, watcher, and correction owners use this module for generic
bucket/prefix normalization. Callers retain their own operation-specific
validation and error context.
"""

from __future__ import annotations

from pathlib import Path


def is_s3_uri(uri: str | Path | None) -> bool:
    """Return whether a location uses the canonical S3 URI scheme.

    Args:
        uri: Optional local path or URI to classify.

    Returns:
        ``True`` when ``uri`` starts with ``s3://``.
    """

    return str(uri or "").startswith("s3://")


def s3_uri(bucket: str, key: str) -> str:
    """Return an S3 URI for a bucket/key pair, or the key when no bucket is known.

    Args:
        bucket: Source or destination S3 bucket name.
        key: Object key or prefix recorded in a map-ingestion report.

    Returns:
        ``s3://<bucket>/<key>`` when ``bucket`` is present, otherwise the original key.
    """

    return f"s3://{bucket}/{key}" if bucket else key


def parse_s3_uri(
    uri: str,
    *,
    preserve_trailing_slash: bool = False,
) -> tuple[str, str]:
    """Parse an S3 URI into a bucket and normalized prefix.

    Args:
        uri: S3 URI to split into bucket and prefix components.
        preserve_trailing_slash: Whether a supplied trailing slash remains on
            the returned prefix. Directory-style S3 listings use this to avoid
            broadening a configured prefix.

    Returns:
        A tuple of the nonempty bucket and prefix without a leading slash.

    Raises:
        ValueError: If ``uri`` does not use ``s3://`` or omits its bucket.
    """

    value = uri.strip()
    if not value.lower().startswith("s3://"):
        raise ValueError(f"Not an s3:// URI: {uri}")
    bucket, _, prefix = value[5:].partition("/")
    bucket = bucket.strip()
    if not bucket:
        raise ValueError(f"Missing bucket in S3 URI: {uri}")
    normalized_prefix = prefix.lstrip("/")
    if not preserve_trailing_slash:
        normalized_prefix = normalized_prefix.rstrip("/")
    return bucket, normalized_prefix


__all__ = ["is_s3_uri", "parse_s3_uri", "s3_uri"]
