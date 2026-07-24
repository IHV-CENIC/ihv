"""Own authenticated ThingsBoard sessions and generic REST transport.

Dashboard, telemetry, and device-sync operations share this module's authentication policy,
JSON request handling, and nested entity-ID normalization. Domain-specific endpoints belong to
their focused client modules instead of the inventory CLI.
"""

from __future__ import annotations

import json as _json
import ssl as _ssl
from dataclasses import dataclass as _dataclass
from pathlib import Path as _Path
from typing import Any as _Any
from urllib.request import Request as _Request, urlopen as _urlopen

from scripts.config_loading import build_ssl_context as _build_ssl_context
from scripts.config_loading import load_config_section as _load_config_section
from scripts.config_placeholders import is_placeholder as _is_placeholder
from scripts.service_urls import normalize_thingsboard_base_url as _normalize_base_url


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
    payload: dict[str, _Any] | None = None,
) -> _Any:
    """Issue a ThingsBoard REST request and decode its JSON body when present.

    Args:
        base_url: Normalized ThingsBoard tenant URL.
        path: API path, including any query string.
        method: HTTP method to send.
        headers: Authentication and caller-provided request headers.
        ssl_context: Optional TLS context for the request.
        payload: Optional JSON object encoded as the request body.

    Returns:
        Decoded JSON response value, or ``None`` for an empty response body.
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
    with _urlopen(request, context=ssl_context) as response:
        body = response.read().decode("utf-8")
    if not body:
        return None
    return _json.loads(body)


def session_request(
    session: ThingsBoardSession,
    *,
    path: str,
    method: str,
    payload: dict[str, _Any] | None = None,
) -> _Any:
    """Issue one authenticated ThingsBoard REST request through a session.

    Domain clients use this boundary after authentication so they do not unpack the
    base URL, headers, and TLS context at each endpoint call. Login keeps using
    :func:`api_request` because no authenticated session exists yet.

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


def entity_id_from_value(raw_value: object) -> str | None:
    """Normalize a nested or flat ThingsBoard entity ID into one string value."""

    if isinstance(raw_value, dict):
        raw_value = raw_value.get("id")
    return raw_value if isinstance(raw_value, str) and raw_value else None


def fetch_current_user(session: ThingsBoardSession) -> dict[str, _Any]:
    """Fetch the current authenticated ThingsBoard user payload.

    Args:
        session: Authenticated ThingsBoard connection for the request.

    Returns:
        Object-shaped current-user payload returned by ThingsBoard.

    Raises:
        ValueError: If the endpoint does not return an object-shaped user payload.
    """

    payload = session_request(
        session,
        path="/api/auth/user",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard /api/auth/user did not return a user payload")
    return payload


def login_headers(
    *,
    base_url: str,
    config: dict[str, _Any],
    ssl_context: _ssl.SSLContext | None,
) -> tuple[dict[str, str], str, bool]:
    """Resolve authentication headers from API-key, static-JWT, or login credentials.

    Raises:
        ValueError: If the configuration is incomplete, still uses placeholders, or the login
            response has no access token.
    """

    auth = config.get("auth") or {}
    api_key = auth.get("api_key")
    if isinstance(api_key, str) and not _is_placeholder(api_key):
        return {"X-Authorization": f"ApiKey {api_key}"}, "api-key", False

    jwt_access_token = auth.get("jwt_access_token")
    if isinstance(jwt_access_token, str) and not _is_placeholder(jwt_access_token):
        refresh = auth.get("jwt_refresh_token")
        return (
            {"X-Authorization": f"Bearer {jwt_access_token}"},
            "jwt-static",
            bool(isinstance(refresh, str) and not _is_placeholder(refresh)),
        )

    username = auth.get("username")
    password = auth.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        raise ValueError(
            "Provide auth.api_key, auth.jwt_access_token, or auth.username/password"
        )
    if _is_placeholder(username) or _is_placeholder(password):
        raise ValueError("ThingsBoard username/password placeholders must be replaced")

    login = api_request(
        base_url=base_url,
        path="/api/auth/login",
        method="POST",
        headers={},
        ssl_context=ssl_context,
        payload={"username": username, "password": password},
    )
    if not isinstance(login, dict) or "token" not in login:
        raise ValueError("ThingsBoard login did not return a JWT token")
    refresh = login.get("refreshToken")
    return (
        {"X-Authorization": f"Bearer {login['token']}"},
        "jwt-login",
        bool(isinstance(refresh, str) and refresh),
    )


def load_authenticated_session(config_path: _Path) -> ThingsBoardSession:
    """Load local credentials and authenticate one ThingsBoard session.

    Args:
        config_path: YAML file containing the ``thingsboard`` configuration section.

    Returns:
        Connection details ready for a domain-specific client request.
    """

    config = _load_config_section(config_path, "thingsboard")
    base_url = _normalize_base_url(str(config.get("url", "")))
    ssl_context = _build_ssl_context(config)
    headers, auth_mode, has_refresh_token = login_headers(
        base_url=base_url,
        config=config,
        ssl_context=ssl_context,
    )
    return ThingsBoardSession(
        base_url=base_url,
        headers=headers,
        ssl_context=ssl_context,
        auth_mode=auth_mode,
        has_refresh_token=has_refresh_token,
    )


__all__ = [
    "ThingsBoardSession",
    "api_request",
    "entity_id_from_value",
    "fetch_current_user",
    "load_authenticated_session",
    "login_headers",
    "session_request",
]
