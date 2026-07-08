"""Python S3 runtime helpers for guarded review-action execution.

This module owns the optional in-process S3 runtime used by review-action copy and delete
operations. The caller still decides which objects are safe to copy or delete; these helpers
cache boto3/botocore clients, normalize head-object checks, and execute verified copy/delete
side effects.
"""

from __future__ import annotations

import os
import threading
from typing import Mapping
from urllib.parse import urlencode

from map.ingestion.review_action_s3_destinations import (
    destination_matches_source,
    existing_destination_copy_state,
)

_THREAD_LOCAL = threading.local()
_NOT_FOUND_ERROR_CODES = frozenset({"404", "NoSuchKey", "NotFound"})
_DEFAULT_CONNECT_TIMEOUT_SECONDS = 5
_DEFAULT_READ_TIMEOUT_SECONDS = 300
_DEFAULT_MAX_ATTEMPTS = 5
_DEFAULT_RETRY_MODE = "adaptive"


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
        config = _python_s3_config()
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


def _python_s3_config() -> "Config":
    """Return bounded botocore settings for review-action S3 requests."""

    from botocore.config import Config

    return Config(
        connect_timeout=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT",
            _DEFAULT_CONNECT_TIMEOUT_SECONDS,
        ),
        read_timeout=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_READ_TIMEOUT",
            _DEFAULT_READ_TIMEOUT_SECONDS,
        ),
        retries=_retry_config(),
        max_pool_connections=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS",
            64,
        ),
        s3={"addressing_style": "path"},
    )


def _positive_int_env(name: str, default: int) -> int:
    """Return a positive integer env setting, or the supplied default."""

    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


def _retry_config() -> dict[str, object]:
    """Return retry settings for throttled S3-compatible endpoints."""

    return {
        "max_attempts": _positive_int_env(
            "MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS",
            _DEFAULT_MAX_ATTEMPTS,
        ),
        "mode": os.environ.get("MAP_REVIEW_ACTION_S3_RETRY_MODE", _DEFAULT_RETRY_MODE),
    }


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


def execute_copy_operation_python_s3(
    bucket: str,
    source_key: str,
    destination_key: str,
    expected_etag: str,
    expected_size: int | None,
    copy_tags: Mapping[str, object],
    endpoint_url: str | None,
    *,
    allow_size_only_destination: bool = False,
) -> dict[str, object]:
    """Execute one guarded copy/tagging operation through a Python S3 client.

    Args:
        bucket: S3 bucket containing both source and destination keys.
        source_key: Existing unsorted source object key.
        destination_key: Sorted destination object key.
        expected_etag: ETag recorded in the approved operation.
        expected_size: Size recorded in the approved operation, when present.
        copy_tags: Tags to replace on the copied destination object.
        endpoint_url: Optional S3-compatible endpoint URL.
        allow_size_only_destination: Whether duplicate-source moves can reuse an existing
            same-size destination when ETags differ.

    Returns:
        Copy execution state used by the review-action report builder.

    Raises:
        FileExistsError: If an existing destination does not match the approved source.
        FileNotFoundError: If the source is absent and the destination is not verified.
        RuntimeError: If S3 checks or copy verification fail.
        ValueError: If the source ETag has drifted from the approval payload.
    """

    from botocore.exceptions import ClientError

    client = python_s3_client(endpoint_url)
    source_payload = python_s3_head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    try:
        destination_payload = client.head_object(Bucket=bucket, Key=destination_key)
    except ClientError as exc:
        if client_error_code(exc) not in _NOT_FOUND_ERROR_CODES:
            raise RuntimeError(
                f"destination object check failed for {destination_key}: {exc}"
            ) from exc
    else:
        destination_state = existing_destination_copy_state(
            source_payload,
            destination_payload,
            expected_etag=expected_etag,
            expected_size=expected_size,
            allow_size_only_destination=allow_size_only_destination,
        )
        if destination_state is not None:
            return destination_state
        raise FileExistsError(destination_key)
    if source_payload is None:
        raise FileNotFoundError(
            f"source object is missing and destination is not verified: {source_key}"
        )
    client.copy(
        CopySource={"Bucket": bucket, "Key": source_key},
        Bucket=bucket,
        Key=destination_key,
        ExtraArgs={
            "TaggingDirective": "REPLACE",
            "Tagging": urlencode(
                {str(key): str(value) for key, value in copy_tags.items()}
            ),
        },
    )
    destination_payload = client.head_object(Bucket=bucket, Key=destination_key)
    if not destination_matches_source(
        source_payload,
        destination_payload,
        expected_etag=expected_etag,
        allow_destination_multipart_etag=True,
    ):
        raise RuntimeError(f"destination copy mismatch for {destination_key}")
    return {"destination_state": "copied", "source_present": True}


def execute_source_delete_python_s3(
    bucket: str,
    source_key: str,
    expected_etag: str,
    endpoint_url: str | None,
) -> str:
    """Delete one source key through a Python S3 client after verifying its ETag.

    Args:
        bucket: S3 bucket containing the source object.
        source_key: Source object key to delete.
        expected_etag: ETag recorded in the approved operation.
        endpoint_url: Optional S3-compatible endpoint URL.

    Returns:
        ``deleted`` when the source was removed, or ``already_absent`` for idempotent reruns.

    Raises:
        RuntimeError: If delete verification fails.
        ValueError: If the source ETag has drifted from the approval payload.
    """

    client = python_s3_client(endpoint_url)
    source_payload = python_s3_head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    if source_payload is None:
        return "already_absent"
    client.delete_object(Bucket=bucket, Key=source_key)
    if python_s3_head_source_or_none(client, bucket, source_key, "") is not None:
        raise RuntimeError(f"source delete verification failed for {source_key}")
    return "deleted"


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
    "execute_copy_operation_python_s3",
    "execute_source_delete_python_s3",
    "python_s3_client",
    "python_s3_head_source_or_none",
]
