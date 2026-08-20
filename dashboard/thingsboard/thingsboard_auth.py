"""Build authenticated ThingsBoard sessions from repository configuration.

This module owns credential-mode selection, login, local configuration loading,
and current-user identity validation. Generic JSON request mechanics live in
:mod:`dashboard.thingsboard.thingsboard_transport`.
"""

from __future__ import annotations

import ssl as _ssl
from pathlib import Path as _Path
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    api_request as _api_request,
    session_request as _session_request,
)
from scripts.config_loading import build_ssl_context as _build_ssl_context
from scripts.config_loading import load_config_section as _load_config_section
from scripts.config_placeholders import is_placeholder as _is_placeholder
from scripts.service_urls import normalize_thingsboard_base_url as _normalize_base_url


THINGSBOARD_CREDENTIALS_PATH = _Path("dashboard/thingsboard-credentials.secret.yaml")


def fetch_current_user(session: _ThingsBoardSession) -> dict[str, _Any]:
    """Fetch the current authenticated ThingsBoard user payload.

    Args:
        session: Authenticated ThingsBoard connection for the request.

    Returns:
        Object-shaped current-user payload returned by ThingsBoard.

    Raises:
        ValueError: If the endpoint does not return an object-shaped user payload.
    """

    payload = _session_request(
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

    Args:
        base_url: Normalized ThingsBoard tenant URL.
        config: ThingsBoard configuration containing an ``auth`` mapping.
        ssl_context: Optional TLS context used by username/password login.

    Returns:
        Authentication headers, the selected mode, and refresh-token availability.

    Raises:
        ValueError: If configuration is incomplete, contains placeholders, or login returns no
            access token.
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

    login = _api_request(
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


def load_authenticated_session(config_path: _Path) -> _ThingsBoardSession:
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
    return _ThingsBoardSession(
        base_url=base_url,
        headers=headers,
        ssl_context=ssl_context,
        auth_mode=auth_mode,
        has_refresh_token=has_refresh_token,
    )


__all__ = [
    "THINGSBOARD_CREDENTIALS_PATH",
    "fetch_current_user",
    "load_authenticated_session",
    "login_headers",
]
