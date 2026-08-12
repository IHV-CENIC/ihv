"""Send authenticated InfluxDB line-protocol write requests.

Callers retain endpoint construction, batching, accepted-status policy, and report ownership.
This module owns the shared HTTP request shape and preserves rejected response bodies so each
recovery workflow can emit its existing domain-specific diagnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class InfluxWriteResponse:
    """Represent one accepted or rejected InfluxDB line write.

    Attributes:
        status: HTTP response status.
        body: Response body, including the diagnostic body from an HTTP error.
    """

    status: int
    body: bytes


def post_line_protocol(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    timeout: int,
    user_agent: str | None = None,
) -> InfluxWriteResponse:
    """Post one line-protocol payload to an exact InfluxDB write endpoint.

    Args:
        endpoint: Complete write URL, including organization, bucket, and precision query.
        token: InfluxDB token authorized for the destination bucket.
        payload: Complete line-protocol request body; an empty body is valid for token probes.
        timeout: Request timeout in seconds.
        user_agent: Optional service identity for long-running collector writes.

    Returns:
        Response status and body for both successful and HTTP-error responses.

    Raises:
        URLError: If the endpoint cannot be reached.
    """

    headers = {
        "Authorization": f"Token {token}",
        "Content-Type": "text/plain; charset=utf-8",
    }
    if user_agent is not None:
        headers["User-Agent"] = user_agent
    request = Request(
        endpoint,
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return InfluxWriteResponse(response.status, response.read())
    except HTTPError as error:
        return InfluxWriteResponse(error.code, error.read())


__all__ = ["InfluxWriteResponse", "post_line_protocol"]
