"""Own normalized S3 URI classification and construction for map-ingestion callers.

Report and planning owners use this module for map-specific URI classification
and construction. Generic bucket/prefix parsing belongs to :mod:`scripts.s3_uri`.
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


__all__ = ["is_s3_uri", "s3_uri"]
