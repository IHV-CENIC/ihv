"""Provide HTTP GET transport for external environmental data sources.

PurpleAir, Weather.gov, and NOAA owners retain their endpoint, header, timeout, credential,
and response-shape policies. This module owns only request execution and response decoding so
those sources do not independently rebuild the same ``urllib`` flow.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from typing import Any
from urllib.request import Request, urlopen


def get_json(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout_seconds: int,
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


def _get_bytes(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout_seconds: int,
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

    if timeout_seconds < 1:
        raise ValueError("timeout_seconds must be positive")
    request = Request(url, headers=dict(headers), method="GET")
    with urlopen(request, timeout=timeout_seconds) as response:
        return response.read()


__all__ = ["get_json", "get_text"]
