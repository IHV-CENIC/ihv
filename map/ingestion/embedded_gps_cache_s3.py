"""Persist embedded-GPS cache payloads through a reusable direct-S3 client.

The embedded-GPS cache performs many small object reads and writes, so this owner keeps boto3
client configuration, connection reuse, URI validation, streaming-body cleanup, and S3 error
translation out of the cache identity and local-dispatch module.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
import json
import os
from typing import Any

from map.environment import positive_int_env as _positive_int_env
from scripts.s3_uri import parse_s3_uri as _parse_s3_uri

_S3_CACHE_MISSING_CODES = frozenset({"404", "NoSuchKey", "NotFound"})
_DEFAULT_S3_CONNECT_TIMEOUT_SECONDS = 5
_DEFAULT_S3_READ_TIMEOUT_SECONDS = 30
_DEFAULT_S3_MAX_ATTEMPTS = 5
_DEFAULT_S3_POOL_CONNECTIONS = 16


def read_s3_cache_payload(uri: str) -> dict[str, Any] | None:
    """Read one embedded-GPS cache payload directly from S3.

    Args:
        uri: S3 object URI for the cache payload.

    Returns:
        The decoded mapping, or ``None`` when the object is absent or its JSON root is not a
        mapping.

    Raises:
        RuntimeError: If the URI is invalid, the response has no readable body, or S3 transport
            fails for a reason other than a missing object.
        json.JSONDecodeError: If the stored object is not valid JSON.
    """

    bucket, key = _parse_cache_s3_uri(uri)
    client = _s3_cache_client()
    from botocore.exceptions import BotoCoreError, ClientError

    body: Any = None
    try:
        response = client.get_object(Bucket=bucket, Key=key)
        body = response.get("Body")
        if body is None or not hasattr(body, "read"):
            raise RuntimeError(f"embedded-GPS cache response has no body: {uri}")
        content = body.read()
    except ClientError as exc:
        error_code = str(exc.response.get("Error", {}).get("Code") or "")
        if error_code in _S3_CACHE_MISSING_CODES:
            return None
        raise RuntimeError(f"embedded-GPS cache read failed for {uri}: {exc}") from exc
    except BotoCoreError as exc:
        raise RuntimeError(f"embedded-GPS cache read failed for {uri}: {exc}") from exc
    finally:
        close = getattr(body, "close", None)
        if callable(close):
            close()
    payload = json.loads(content)
    return dict(payload) if isinstance(payload, Mapping) else None


def write_s3_cache_payload(uri: str, payload: Mapping[str, Any]) -> None:
    """Write one stable embedded-GPS cache payload directly to S3.

    Args:
        uri: Destination S3 object URI.
        payload: JSON-serializable cache payload.

    Raises:
        RuntimeError: If the URI is invalid or S3 transport fails.
    """

    bucket, key = _parse_cache_s3_uri(uri)
    body = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        _s3_cache_client().put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            ContentType="application/json",
        )
    except (BotoCoreError, ClientError) as exc:
        raise RuntimeError(f"embedded-GPS cache write failed for {uri}: {exc}") from exc


def _parse_cache_s3_uri(uri: str) -> tuple[str, str]:
    """Return the bucket and object key for one cache URI.

    Args:
        uri: S3 cache object URI to parse.

    Returns:
        Bucket and nonempty object key.

    Raises:
        RuntimeError: If the URI is invalid or omits its object key.
    """

    try:
        bucket, key = _parse_s3_uri(uri)
    except ValueError as exc:
        raise RuntimeError(f"invalid embedded-GPS cache URI: {uri}") from exc
    if not key:
        raise RuntimeError(f"embedded-GPS cache URI has no object key: {uri}")
    return bucket, key


def _s3_cache_client() -> Any:
    """Return a reusable boto3 client for the current cache environment.

    Returns:
        Cached S3 client keyed by the resolved endpoint, region, timeout, retry, and connection
        pool settings.
    """

    return _cached_s3_cache_client(
        os.environ.get("S3_ENDPOINT_URL") or None,
        os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT",
            _DEFAULT_S3_CONNECT_TIMEOUT_SECONDS,
        ),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT",
            _DEFAULT_S3_READ_TIMEOUT_SECONDS,
        ),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS",
            _DEFAULT_S3_MAX_ATTEMPTS,
        ),
        _positive_int_env(
            "MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS",
            _DEFAULT_S3_POOL_CONNECTIONS,
        ),
        os.environ.get("MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE", "adaptive"),
    )


@lru_cache(maxsize=8)
def _cached_s3_cache_client(
    endpoint_url: str | None,
    region_name: str,
    connect_timeout: int,
    read_timeout: int,
    max_attempts: int,
    max_pool_connections: int,
    retry_mode: str,
) -> Any:
    """Build one direct-S3 client for a resolved cache configuration.

    Args:
        endpoint_url: Optional S3-compatible endpoint URL.
        region_name: AWS region passed to boto3.
        connect_timeout: Maximum connection-establishment time in seconds.
        read_timeout: Maximum response-read time in seconds.
        max_attempts: Maximum botocore retry attempts.
        max_pool_connections: Maximum reusable HTTP connections.
        retry_mode: Botocore retry strategy name.

    Returns:
        Configured boto3 S3 client.
    """

    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region_name,
        config=Config(
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            retries={"max_attempts": max_attempts, "mode": retry_mode},
            max_pool_connections=max_pool_connections,
            s3={"addressing_style": "path"},
        ),
    )


__all__ = ["read_s3_cache_payload", "write_s3_cache_payload"]
