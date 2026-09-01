"""Adapt authenticated InfluxDB mutations to the shared dashboard HTTP transport.

Callers retain endpoint construction, batching, accepted-status policy, and report ownership.
This module owns token authentication and content-type policy; the dashboard transport owns
request execution and preserves rejected response bodies for caller-specific diagnostics.
"""

from __future__ import annotations

from dashboard.http_transport import HttpResponse as _HttpResponse
from dashboard.http_transport import post_bytes as _post_bytes


def post_payload(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    content_type: str,
    timeout: int,
    user_agent: str | None = None,
) -> _HttpResponse:
    """Post one byte payload to an exact authenticated InfluxDB endpoint.

    Args:
        endpoint: Complete mutation URL, including any required query parameters.
        token: InfluxDB token authorized for the requested mutation.
        payload: Complete request body; an empty body is valid for token probes.
        content_type: Media type describing ``payload``.
        timeout: Request timeout in seconds.
        user_agent: Optional service identity for the request.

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
    )


def post_line_protocol(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    timeout: int,
    user_agent: str | None = None,
) -> _HttpResponse:
    """Post line protocol through the authenticated InfluxDB mutation policy.

    Args:
        endpoint: Complete write URL, including organization, bucket, and precision.
        token: InfluxDB token authorized for the write.
        payload: Complete line-protocol request body.
        timeout: Request timeout in seconds.
        user_agent: Optional workflow identity for the request.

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
    )


__all__ = ["post_line_protocol", "post_payload"]
