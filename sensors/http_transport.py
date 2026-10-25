"""Run bounded HTTP requests shared by dashboard data, query, and delivery owners.

Environmental collectors retain URL, header, timeout, and response-shape policy. InfluxDB
query and mutation owners plus ChirpStack replay retain authentication, media type, payload,
stream decoding, and accepted-status policy. This module owns request construction and
execution, environmental response decoding, and complete status/body capture for both
successful and HTTP-error POST responses.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
import json
from typing import Any, Literal
from urllib.error import HTTPError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class HttpResponse:
    """Retain one complete bounded HTTP response.

    Attributes:
        status: HTTP response status code.
        body: Response body consumed before the request closes.
    """

    status: int
    body: bytes


@contextmanager
def open_http_response(
    url: str,
    *,
    method: Literal["GET", "POST"],
    headers: Mapping[str, str],
    timeout_seconds: float,
    payload: bytes | None = None,
) -> Iterator[Any]:
    """Open one bounded HTTP response stream through the canonical request executor.

    Args:
        url: Absolute source or destination URL.
        method: Explicit supported HTTP method.
        headers: Caller-owned request headers.
        timeout_seconds: Socket timeout passed directly to ``urlopen``.
        payload: Optional exact request body.

    Yields:
        Open urllib response for caller-owned streaming or complete body consumption.

    Raises:
        OSError: If the request cannot be completed or the server rejects it.
    """

    request = Request(
        url,
        data=payload,
        headers=dict(headers),
        method=method,
    )
    with urlopen(request, timeout=timeout_seconds) as response:
        yield response


def get_json(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout_seconds: float,
    allow_empty: bool = False,
) -> Any:
    """Fetch and decode one JSON document.

    Args:
        url: Absolute source URL.
        headers: Source-specific HTTP headers.
        timeout_seconds: Positive socket timeout passed to ``urlopen``.
        allow_empty: Whether an empty response body maps to ``None``.

    Returns:
        Decoded JSON value, or ``None`` for an allowed empty body.

    Raises:
        ValueError: If ``timeout_seconds`` is not positive.
        json.JSONDecodeError: If a required response body is empty or invalid JSON.
        OSError: If the request cannot be completed.
    """

    body = _get_bytes(url, headers=headers, timeout_seconds=timeout_seconds)
    if not body and allow_empty:
        return None
    return json.loads(body.decode("utf-8"))


def get_text(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout_seconds: int,
    encoding: str = "utf-8",
) -> str:
    """Fetch and decode one text document.

    Args:
        url: Absolute source URL.
        headers: Source-specific HTTP headers.
        timeout_seconds: Positive socket timeout passed to ``urlopen``.
        encoding: Text codec used to decode the response bytes.

    Returns:
        Decoded response text, including an empty response when the source returns one.

    Raises:
        ValueError: If ``timeout_seconds`` is not positive.
        LookupError: If ``encoding`` is unknown.
        UnicodeDecodeError: If the response is invalid for ``encoding``.
        OSError: If the request cannot be completed.
    """

    return _get_bytes(
        url,
        headers=headers,
        timeout_seconds=timeout_seconds,
    ).decode(encoding)


def post_bytes(
    url: str,
    *,
    payload: bytes,
    headers: Mapping[str, str],
    timeout_seconds: int,
) -> HttpResponse:
    """POST one byte payload and consume success or HTTP-error response evidence.

    Args:
        url: Absolute destination URL.
        payload: Exact request body supplied by the delivery owner.
        headers: Destination-specific request headers.
        timeout_seconds: Socket timeout passed to ``urlopen``.

    Returns:
        Status and complete response body for both successful and rejected HTTP responses.

    Raises:
        OSError: If the request cannot be completed before receiving an HTTP response.
    """

    try:
        with open_http_response(
            url,
            method="POST",
            headers=headers,
            timeout_seconds=timeout_seconds,
            payload=payload,
        ) as response:
            return HttpResponse(response.status, response.read())
    except HTTPError as error:
        with error:
            return HttpResponse(error.code, error.read())


def _get_bytes(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout_seconds: float,
) -> bytes:
    """Execute one GET and return its complete response body.

    Args:
        url: Absolute source URL.
        headers: Source-specific HTTP headers.
        timeout_seconds: Positive socket timeout passed to ``urlopen``.

    Returns:
        Raw response bytes.

    Raises:
        ValueError: If ``timeout_seconds`` is not positive.
        OSError: If the request cannot be completed.
    """

    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    with open_http_response(
        url,
        method="GET",
        headers=headers,
        timeout_seconds=timeout_seconds,
    ) as response:
        return response.read()


__all__ = ["HttpResponse", "get_json", "get_text", "open_http_response", "post_bytes"]
