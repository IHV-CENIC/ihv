"""Adapt authenticated InfluxDB mutations to the shared dashboard HTTP transport.

This module owns token authentication, content-type policy, the ``/api/v2/write``
endpoint shape, and the accepted-status policy shared by the nanosecond bucket
writers. Callers retain batching and report ownership. The dashboard transport owns
request execution and preserves rejected response bodies for caller diagnostics.

A writer with its own accepted-status policy, such as the PurpleAir collector, builds
its endpoint with :func:`bucket_write_endpoint` and keeps its own response check.
"""

from __future__ import annotations

import ssl
from urllib.parse import urlencode

from sensors.transport.http_transport import HttpResponse as _HttpResponse
from sensors.transport.http_transport import post_bytes as _post_bytes


ACCEPTED_WRITE_STATUS = 204
_REJECTION_BODY_LIMIT = 500


def post_payload(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    content_type: str,
    timeout: int,
    user_agent: str | None = None,
    ssl_context: ssl.SSLContext | None = None,
) -> _HttpResponse:
    """Post one byte payload to an exact authenticated InfluxDB endpoint.

    Args:
        endpoint: Complete mutation URL, including any required query parameters.
        token: InfluxDB token authorized for the requested mutation.
        payload: Complete request body; an empty body is valid for token probes.
        content_type: Media type describing ``payload``.
        timeout: Request timeout in seconds.
        user_agent: Optional service identity for the request.
        ssl_context: TLS context for the endpoint. ``None`` uses the default context.

    Returns:
        Response status and body for both successful and HTTP-error responses.

    Raises:
        URLError: If the endpoint cannot be reached.
    """

    headers = {
        "Authorization": f"Token {token}",
        "Content-Type": content_type,
    }
    if user_agent is not None:
        headers["User-Agent"] = user_agent
    return _post_bytes(
        endpoint,
        payload=payload,
        headers=headers,
        timeout_seconds=timeout,
        ssl_context=ssl_context,
    )


def post_line_protocol(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    timeout: int,
    user_agent: str | None = None,
    ssl_context: ssl.SSLContext | None = None,
) -> _HttpResponse:
    """Post line protocol through the authenticated InfluxDB mutation policy.

    Args:
        endpoint: Complete write URL, including organization, bucket, and precision.
        token: InfluxDB token authorized for the write.
        payload: Complete line-protocol request body.
        timeout: Request timeout in seconds.
        user_agent: Optional workflow identity for the request.
        ssl_context: TLS context for the endpoint. ``None`` uses the default context.

    Returns:
        Response status and body for successful or rejected writes.

    Raises:
        URLError: If the endpoint cannot be reached.
    """

    return post_payload(
        endpoint,
        token=token,
        payload=payload,
        content_type="text/plain; charset=utf-8",
        timeout=timeout,
        user_agent=user_agent,
        ssl_context=ssl_context,
    )


def bucket_write_endpoint(base_url: str, *, org: str, bucket: str, precision: str) -> str:
    """Build the InfluxDB v2 write URL for one organization, bucket, and precision.

    Args:
        base_url: InfluxDB base URL, with or without a trailing slash.
        org: InfluxDB organization.
        bucket: Destination bucket.
        precision: Timestamp precision, such as ``ns`` or ``ms``.

    Returns:
        The complete write URL, including the encoded query string.
    """

    query = urlencode({"org": org, "bucket": bucket, "precision": precision})
    return f"{base_url.rstrip('/')}/api/v2/write?{query}"


def write_bucket_lines(
    base_url: str,
    *,
    token: str,
    org: str,
    bucket: str,
    payload: bytes,
    timeout: int,
    description: str,
) -> int:
    """Write one nanosecond-precision line-protocol batch and require acceptance.

    InfluxDB answers an accepted write with ``204`` and no body, so any other status is
    a rejection. The rejection body is truncated because it can repeat the submitted
    lines, which would put telemetry values into logs.

    Args:
        base_url: InfluxDB base URL, with or without a trailing slash.
        token: InfluxDB token authorized for the write.
        org: InfluxDB organization.
        bucket: Destination bucket.
        payload: Complete line-protocol request body.
        timeout: Request timeout in seconds.
        description: Writer identity used in the rejection message.

    Returns:
        The accepted response status.

    Raises:
        ValueError: If InfluxDB rejects the write.
        URLError: If the endpoint cannot be reached.
    """

    response = post_line_protocol(
        bucket_write_endpoint(base_url, org=org, bucket=bucket, precision="ns"),
        token=token,
        payload=payload,
        timeout=timeout,
    )
    if response.status != ACCEPTED_WRITE_STATUS:
        message = response.body.decode(errors="replace")[:_REJECTION_BODY_LIMIT]
        raise ValueError(f"{description} returned HTTP {response.status}: {message}")
    return response.status


__all__ = [
    "ACCEPTED_WRITE_STATUS",
    "bucket_write_endpoint",
    "post_line_protocol",
    "post_payload",
    "write_bucket_lines",
]
