"""Classify, construct, and parse canonical S3 URIs for operational modules.

The helpers here own only URI classification, construction, and bucket/prefix
normalization. Each caller retains its own endpoint, listing-delimiter, and
object-operation policy.
"""

from __future__ import annotations

from pathlib import Path


def is_s3_uri(uri: str | Path | None) -> bool:
    """Return whether a location uses the canonical S3 URI scheme.

    Args:
        uri: Optional local path or URI to classify.

    Returns:
        ``True`` when ``uri`` starts with the case-sensitive ``s3://`` scheme.
    """

    return str(uri or "").startswith("s3://")


def s3_uri(bucket: str, key: str) -> str:
    """Return an S3 URI for a bucket/key pair, or the key without a bucket.

    Args:
        bucket: Source or destination S3 bucket name.
        key: Object key or prefix to record.

    Returns:
        ``s3://<bucket>/<key>`` when ``bucket`` is present, otherwise ``key``.
    """

    return f"s3://{bucket}/{key}" if bucket else key


def parse_s3_uri(
    uri: str,
    *,
    preserve_trailing_slash: bool = False,
) -> tuple[str, str]:
    """Split an S3 URI into a nonempty bucket and normalized prefix.

    Args:
        uri: S3 URI to parse. Surrounding whitespace is ignored and the scheme
            comparison is case-insensitive.
        preserve_trailing_slash: Keep a supplied trailing slash on the prefix
            for directory-style object listings.

    Returns:
        The URI bucket and prefix without leading slashes. Unless
        ``preserve_trailing_slash`` is set, the prefix also has no trailing
        slashes.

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


def safe_relative_s3_key(key: str, prefix: str) -> str | None:
    """Return a locally safe relative key below an exact S3 prefix.

    Empty paths and dot segments are rejected before mapping an object key to disk.
    """

    root = prefix.strip("/") + "/"
    if not key.startswith(root):
        return None
    relative = key[len(root) :].rstrip("/")
    if not relative or any(part in {"", ".", ".."} for part in relative.split("/")):
        return None
    return relative


__all__ = ["is_s3_uri", "parse_s3_uri", "s3_uri", "safe_relative_s3_key"]
