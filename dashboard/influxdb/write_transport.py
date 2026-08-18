"""Send authenticated InfluxDB mutation requests.

Callers retain endpoint construction, batching, accepted-status policy, and report ownership.
This module owns shared byte-payload POST mechanics and preserves rejected response bodies so
each recovery workflow can emit its existing domain-specific diagnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class InfluxResponse:
    """Represent one accepted or rejected InfluxDB mutation.

    Attributes:
        status: HTTP response status.
        body: Response body, including the diagnostic body from an HTTP error.
    """

    status: int
    body: bytes


def post_payload(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    content_type: str,
    timeout: int,
    user_agent: str | None = None,
) -> InfluxResponse:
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
    request = Request(
        endpoint,
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return InfluxResponse(response.status, response.read())
    except HTTPError as error:
        with error:
            return InfluxResponse(error.code, error.read())


def post_line_protocol(
    endpoint: str,
    *,
    token: str,
    payload: bytes,
    timeout: int,
    user_agent: str | None = None,
) -> InfluxResponse:
    """Post line protocol through the shared authenticated mutation transport."""

    return post_payload(
        endpoint,
        token=token,
        payload=payload,
        content_type="text/plain; charset=utf-8",
        timeout=timeout,
        user_agent=user_agent,
    )


__all__ = ["InfluxResponse", "post_line_protocol", "post_payload"]
