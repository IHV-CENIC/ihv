"""Inspect sources for guarded review actions.

This module owns missing-object classification and source ETag validation. Review-action
mutations live in ``review_action_s3_operations``, and ``ingestion.storage.s3_clients`` builds
their clients.
"""

from __future__ import annotations

from typing import Mapping, TYPE_CHECKING

from storage.s3.s3_client import is_missing_object_error as _is_missing_object_error
from storage.s3.s3_object_metadata import normalize_s3_etag

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


def head_source_or_none(
    client: S3Client,
    bucket: str,
    source_key: str,
    expected_etag: str,
) -> Mapping[str, object] | None:
    """Return a matching source head payload, or ``None`` when the key is absent.

    Args:
        client: boto3 or botocore S3 client.
        bucket: S3 bucket containing the source key.
        source_key: Source object key to verify.
        expected_etag: Recorded source ETag. Empty values skip ETag comparison.

    Returns:
        Head-object payload when the source exists, otherwise ``None`` for missing sources.

    Raises:
        RuntimeError: If the head-object request fails for a reason other than a missing key.
        ValueError: If the source object exists but no longer matches ``expected_etag``.
    """

    from botocore.exceptions import ClientError

    try:
        source_payload = client.head_object(Bucket=bucket, Key=source_key)
    except ClientError as exc:
        if _is_missing_object_error(exc):
            return None
        raise RuntimeError(f"source object check failed for {source_key}: {exc}") from exc
    actual_etag = normalize_s3_etag(source_payload.get("ETag"))
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    return source_payload


__all__ = ["head_source_or_none"]
