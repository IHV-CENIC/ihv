"""Python S3 client helpers for guarded review-action execution.

This module owns the optional in-process S3 runtime used by review-action copy and delete
operations. The caller still decides which objects are safe to copy or delete; these helpers
only cache boto3/botocore clients and normalize source head-object checks.
"""

from __future__ import annotations

import os
import threading
from typing import Mapping

_THREAD_LOCAL = threading.local()
_NOT_FOUND_ERROR_CODES = frozenset({"404", "NoSuchKey", "NotFound"})


def python_s3_client(endpoint_url: str | None) -> object:
    """Return a thread-local boto3 or botocore S3 client.

    Args:
        endpoint_url: Optional S3-compatible endpoint URL. ``S3_ENDPOINT_URL`` is used when
            this argument is empty.

    Returns:
        Cached S3 client for the configured runtime, endpoint, region, and connection pool.
    """

    from botocore.config import Config

    clients = getattr(_THREAD_LOCAL, "s3_clients", None)
    if clients is None:
        clients = {}
        _THREAD_LOCAL.s3_clients = clients
    runtime = os.environ.get("MAP_REVIEW_ACTION_S3_RUNTIME", "boto3").lower()
    effective_endpoint_url = endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None
    key = f"{runtime}:{effective_endpoint_url or ''}"
    if key not in clients:
        config = Config(
            max_pool_connections=int(
                os.environ.get("MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS", "64")
            ),
            s3={"addressing_style": "path"},
        )
        if runtime == "botocore":
            import botocore.session

            session = botocore.session.get_session()
            clients[key] = session.create_client(
                "s3",
                endpoint_url=effective_endpoint_url,
                region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
                config=config,
            )
        else:
            import boto3

            clients[key] = boto3.client(
                "s3",
                endpoint_url=effective_endpoint_url,
                region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
                config=config,
            )
    return clients[key]


def python_s3_head_source_or_none(
    client: object,
    bucket: str,
    source_key: str,
    expected_etag: str,
) -> Mapping[str, object] | None:
    """Return a source head payload, or ``None`` when the key is absent.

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
        if client_error_code(exc) in _NOT_FOUND_ERROR_CODES:
            return None
        raise RuntimeError(f"source object check failed for {source_key}: {exc}") from exc
    actual_etag = str(source_payload.get("ETag") or "").strip('"')
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    return source_payload


def client_error_code(exc: Exception) -> str:
    """Return the botocore client error code if present.

    Args:
        exc: Exception raised by a boto3 or botocore client call.

    Returns:
        Error code string from the botocore response payload, or an empty string.
    """

    response = getattr(exc, "response", {}) or {}
    return str((response.get("Error") or {}).get("Code") or "")


__all__ = [
    "client_error_code",
    "python_s3_client",
    "python_s3_head_source_or_none",
]
