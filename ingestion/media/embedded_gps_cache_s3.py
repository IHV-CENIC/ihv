"""Persist embedded-GPS cache payloads through a reusable direct-S3 client.

The embedded-GPS cache performs many small object reads and writes, so this owner keeps boto3
client configuration, connection reuse, URI validation, streaming-body cleanup, and S3 error
translation out of the cache identity and local-dispatch module.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from typing import Any

from ingestion.storage.s3_clients import GPS_CACHE_PROFILE, s3_client
from storage.s3.s3_client import is_missing_object_error
from storage.s3.s3_uri import parse_s3_uri as _parse_s3_uri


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
    client = s3_client(GPS_CACHE_PROFILE)
    from botocore.exceptions import BotoCoreError, ClientError

    body: Any = None
    try:
        response = client.get_object(Bucket=bucket, Key=key)
        body = response.get("Body")
        if body is None or not hasattr(body, "read"):
            raise RuntimeError(f"embedded-GPS cache response has no body: {uri}")
        content = body.read()
    except ClientError as exc:
        if is_missing_object_error(exc):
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
        s3_client(GPS_CACHE_PROFILE).put_object(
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


__all__ = ["read_s3_cache_payload", "write_s3_cache_payload"]
