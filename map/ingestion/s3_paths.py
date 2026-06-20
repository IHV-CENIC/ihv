"""Shared S3 path helpers for map-ingestion report payloads."""

from __future__ import annotations


def s3_uri(bucket: str, key: str) -> str:
    """Return an S3 URI for a bucket/key pair, or the key when no bucket is known.

    Args:
        bucket: Source or destination S3 bucket name.
        key: Object key or prefix recorded in a map-ingestion report.

    Returns:
        ``s3://<bucket>/<key>`` when ``bucket`` is present, otherwise the original key.
    """

    return f"s3://{bucket}/{key}" if bucket else key


__all__ = ["s3_uri"]
