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

from map.s3_client import S3ClientRuntime as _S3ClientRuntime
from map.s3_client import build_s3_client as _build_s3_client
from scripts.environment import positive_int_env as _positive_int_env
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
        _S3ClientRuntime(
            endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
            region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
            connect_timeout=_positive_int_env(
                "MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT",
                _DEFAULT_S3_CONNECT_TIMEOUT_SECONDS,
                invalid_as_default=True,
            ),
            read_timeout=_positive_int_env(
                "MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT",
                _DEFAULT_S3_READ_TIMEOUT_SECONDS,
                invalid_as_default=True,
            ),
            max_attempts=_positive_int_env(
                "MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS",
                _DEFAULT_S3_MAX_ATTEMPTS,
                invalid_as_default=True,
            ),
            max_pool_connections=_positive_int_env(
                "MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS",
                _DEFAULT_S3_POOL_CONNECTIONS,
                invalid_as_default=True,
            ),
            retry_mode=os.environ.get(
                "MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE",
                "adaptive",
            ),
            addressing_style="path",
        )
    )


@lru_cache(maxsize=8)
def _cached_s3_cache_client(
    runtime: _S3ClientRuntime,
) -> Any:
    """Build one direct-S3 client for a resolved cache configuration.

    Args:
        runtime: Fully resolved shared S3 client settings used as the cache identity.

    Returns:
        Configured boto3 S3 client.
    """

    return _build_s3_client(runtime)


__all__ = ["read_s3_cache_payload", "write_s3_cache_payload"]
