"""Build boto3 clients and inspect sources for guarded review actions.

This module owns thread-local client reuse, bounded runtime configuration, missing-object
classification, and source ETag validation. Review-action mutations live in
``review_action_s3_operations``.
"""

from __future__ import annotations

import threading
from typing import Mapping, TYPE_CHECKING

from map.ingestion.review_action_s3_config import (
    review_action_s3_runtime as _review_action_s3_runtime,
)
from map.s3_client import build_s3_client as _build_s3_client
from scripts.s3_object_metadata import normalize_s3_etag

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

_THREAD_LOCAL = threading.local()
_NOT_FOUND_ERROR_CODES = frozenset({"404", "NoSuchKey", "NotFound"})


def review_action_s3_client(endpoint_url: str | None) -> S3Client:
    """Return a thread-local boto3 S3 client.

    Args:
        endpoint_url: Optional S3-compatible endpoint URL. ``S3_ENDPOINT_URL`` is used when
            this argument is empty.

    Returns:
        Cached S3 client for the complete resolved transport runtime.
    """

    clients = getattr(_THREAD_LOCAL, "s3_clients", None)
    if clients is None:
        clients = {}
        _THREAD_LOCAL.s3_clients = clients
    runtime = _review_action_s3_runtime(endpoint_url)
    if runtime not in clients:
        clients[runtime] = _build_s3_client(runtime)
    return clients[runtime]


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
        if is_missing_object_error(exc):
            return None
        raise RuntimeError(f"source object check failed for {source_key}: {exc}") from exc
    actual_etag = normalize_s3_etag(source_payload.get("ETag"))
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    return source_payload


def is_missing_object_error(exc: Exception) -> bool:
    """Return whether a botocore client error identifies an absent S3 object."""

    return client_error_code(exc) in _NOT_FOUND_ERROR_CODES


def client_error_code(exc: Exception) -> str:
    """Return the botocore client error code, or an empty string when unavailable."""

    response = getattr(exc, "response", {}) or {}
    return str((response.get("Error") or {}).get("Code") or "")


__all__ = [
    "client_error_code",
    "head_source_or_none",
    "is_missing_object_error",
    "review_action_s3_client",
]
