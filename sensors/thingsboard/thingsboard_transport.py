"""Provide generic JSON transport for authenticated ThingsBoard sessions.

Authentication policy lives in :mod:`sensors.thingsboard.thingsboard_auth`.
Domain clients consume the typed session here so endpoint code does not unpack
connection details or reimplement JSON request handling.
"""

from __future__ import annotations

import json as _json
import ssl as _ssl
from dataclasses import dataclass as _dataclass
from typing import Any as _Any
from urllib.request import Request as _Request, urlopen as _urlopen

from common.io.json_helpers import required_json_container as _required_json_container


@_dataclass(frozen=True)
class ThingsBoardSession:
    """Authenticated connection details shared by one ThingsBoard operation.

    Attributes:
        base_url: Normalized tenant base URL.
        headers: Authentication headers for subsequent REST requests.
        ssl_context: Optional TLS context derived from the local credentials file.
        auth_mode: Authentication path used to build ``headers``.
        has_refresh_token: Whether the supplied or acquired JWT has a refresh token.
    """

    base_url: str
    headers: dict[str, str]
    ssl_context: _ssl.SSLContext | None
    auth_mode: str
    has_refresh_token: bool


def api_request(
    *,
    base_url: str,
    path: str,
    method: str,
    headers: dict[str, str],
    ssl_context: _ssl.SSLContext | None,
    payload: _Any | None = None,
    timeout_seconds: int | None = None,
) -> _Any:
    """Issue a ThingsBoard REST request and decode its JSON body when present.

    Args:
        base_url: Normalized ThingsBoard tenant URL.
        path: API path, including any query string.
        method: HTTP method to send.
        headers: Authentication and caller-provided request headers.
        ssl_context: Optional TLS context for the request.
        payload: Optional JSON object encoded as the request body.
        timeout_seconds: Optional positive socket timeout passed to ``urlopen``.

    Returns:
        Decoded JSON response value, or ``None`` for an empty response body.

    Raises:
        ValueError: If ``timeout_seconds`` is not positive.
    """

    data = None
    request_headers = {**headers}
    if payload is not None:
        data = _json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request_headers.setdefault("Accept", "application/json")
    request = _Request(
        f"{base_url}{path}",
        data=data,
        headers=request_headers,
        method=method,
    )
    if timeout_seconds is not None and timeout_seconds < 1:
        raise ValueError("timeout_seconds must be positive")
    if timeout_seconds is None:
        response = _urlopen(request, context=ssl_context)
    else:
        response = _urlopen(request, context=ssl_context, timeout=timeout_seconds)
    with response:
        body = response.read().decode("utf-8")
    if not body:
        return None
    return _json.loads(body)


def session_request(
    session: ThingsBoardSession,
    *,
    path: str,
    method: str,
    payload: _Any | None = None,
) -> _Any:
    """Issue one REST request through an authenticated ThingsBoard session.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        path: API path, including any query string.
        method: HTTP method to send.
        payload: Optional JSON object encoded as the request body.

    Returns:
        Decoded JSON response value, or ``None`` for an empty response body.
    """

    return api_request(
        base_url=session.base_url,
        path=path,
        method=method,
        headers=session.headers,
        ssl_context=session.ssl_context,
        payload=payload,
    )


def session_object_request(
    session: ThingsBoardSession,
    *,
    path: str,
    method: str,
    error_message: str,
    payload: _Any | None = None,
) -> dict[str, _Any]:
    """Issue an authenticated request and require an object-shaped JSON response.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        path: API path, including any query string.
        method: HTTP method to send.
        error_message: Endpoint-specific diagnostic used for a non-object response.
        payload: Optional JSON object encoded as the request body.

    Returns:
        Object-shaped decoded JSON from the endpoint.

    Raises:
        ValueError: If the endpoint response is not a JSON object.
    """

    return _required_json_container(
        session_request(
            session,
            path=path,
            method=method,
            payload=payload,
        ),
        "response",
        dict,
        error_message=error_message,
    )


def session_list_request(
    session: ThingsBoardSession,
    *,
    path: str,
    method: str,
    error_message: str,
    payload: _Any | None = None,
) -> list[_Any]:
    """Issue an authenticated request and require a list-shaped JSON response.

    Args:
        session: Authenticated ThingsBoard connection for the request.
        path: API path, including any query string.
        method: HTTP method to send.
        error_message: Endpoint-specific diagnostic used for a non-list response.
        payload: Optional JSON object encoded as the request body.

    Returns:
        List-shaped decoded JSON from the endpoint.

    Raises:
        ValueError: If the endpoint response is not a JSON list.
    """

    return _required_json_container(
        session_request(
            session,
            path=path,
            method=method,
            payload=payload,
        ),
        "response",
        list,
        error_message=error_message,
    )


__all__ = [
    "ThingsBoardSession",
    "api_request",
    "session_list_request",
    "session_object_request",
    "session_request",
]
