"""Build authenticated request contexts for InfluxDB operator workflows.

The API and Flux transports consume :class:`InfluxRequestContext` without owning credential
loading, authentication selection, TLS setup, or organization configuration.
"""

from __future__ import annotations

import base64
import ssl
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sensors.transport.http_transport import open_http_response
from sensors.transport.service_config import (
    build_ssl_context,
    is_placeholder,
    load_config_section,
    normalize_influxdb_base_url,
)


INFLUXDB_CREDENTIALS_PATH = Path("_private/credentials/influxdb-credentials.secret.yaml")


@dataclass(frozen=True)
class InfluxRequestContext:
    """Carry one authenticated InfluxDB request contract across an operator run.

    Attributes:
        base_url: Normalized InfluxDB API base URL.
        config: Loaded InfluxDB configuration, including organization selection.
        headers: Authentication headers for API calls.
        auth_mode: Selected authentication path, such as ``"token"`` or ``"session"``.
        ssl_context: TLS context configured for the target endpoint.
    """

    base_url: str
    config: dict[str, Any]
    headers: dict[str, str]
    auth_mode: str
    ssl_context: ssl.SSLContext | None


def load_config(path: Path) -> dict[str, Any]:
    """Load the InfluxDB section from a credentials configuration file.

    Args:
        path: YAML configuration path containing an ``influxdb`` section.

    Returns:
        Loaded InfluxDB configuration mapping.
    """

    return load_config_section(path, "influxdb")


def basic_auth_header(config: dict[str, Any]) -> str:
    """Build an HTTP Basic authorization header from configured credentials.

    Args:
        config: Loaded InfluxDB configuration.

    Returns:
        Base64-encoded HTTP Basic authorization value.

    Raises:
        ValueError: If no literal username and password are configured.
    """

    auth = config.get("auth") or {}
    username = auth.get("username")
    password = auth.get("password")
    if isinstance(username, str) and isinstance(password, str):
        if not is_placeholder(username) and not is_placeholder(password):
            raw = f"{username}:{password}".encode("utf-8")
            basic = base64.b64encode(raw).decode("ascii")
            return f"Basic {basic}"
    raise ValueError("No usable InfluxDB username/password found for session bootstrap")


def build_auth_headers(config: dict[str, Any]) -> tuple[dict[str, str], str]:
    """Select token auth or Basic-auth session bootstrap headers.

    Args:
        config: Loaded InfluxDB configuration.

    Returns:
        Authentication headers and the selected authentication mode.
    """

    auth = config.get("auth") or {}
    token_read = auth.get("token_read")
    if isinstance(token_read, str) and not is_placeholder(token_read):
        return {"Authorization": f"Token {token_read}"}, "token"
    return {"Authorization": basic_auth_header(config)}, "basic-bootstrap"


def signin_session_headers(
    *,
    base_url: str,
    config: dict[str, Any],
    ssl_context: ssl.SSLContext | None,
) -> tuple[dict[str, str], str]:
    """Exchange Basic credentials for an InfluxDB session cookie.

    Args:
        base_url: Normalized InfluxDB API base URL.
        config: Loaded InfluxDB configuration.
        ssl_context: TLS context for the target endpoint.

    Returns:
        Session-cookie headers and the ``"session"`` authentication mode.

    Raises:
        ValueError: If a successful sign-in does not return a session cookie.
    """

    with open_http_response(
        f"{base_url}/api/v2/signin",
        method="POST",
        headers={"Authorization": basic_auth_header(config)},
        ssl_context=ssl_context,
    ) as response:
        cookie = response.headers.get("Set-Cookie")
    if not cookie:
        raise ValueError("InfluxDB signin succeeded but did not return a session cookie")
    return {"Cookie": cookie.split(";", 1)[0]}, "session"


def load_request_context(config_path: Path) -> InfluxRequestContext:
    """Load configuration and establish an authenticated request context.

    Args:
        config_path: Path to the InfluxDB credentials configuration.

    Returns:
        Normalized URL, auth headers, selected auth mode, TLS context, and original config.

    Raises:
        ValueError: If the configured authentication cannot establish a usable session.
    """

    config = load_config(config_path)
    base_url = normalize_influxdb_base_url(str(config.get("url", "")))
    headers, auth_mode = build_auth_headers(config)
    ssl_context = build_ssl_context(config)
    if auth_mode == "basic-bootstrap":
        headers, auth_mode = signin_session_headers(
            base_url=base_url,
            config=config,
            ssl_context=ssl_context,
        )
    return InfluxRequestContext(
        base_url=base_url,
        config=config,
        headers=headers,
        auth_mode=auth_mode,
        ssl_context=ssl_context,
    )


def token_request_context(
    config: dict[str, Any], token: str, *, auth_mode: str
) -> InfluxRequestContext:
    """Build a request context for one given token, with no sign-in call.

    An operator token and a freshly created read token both use this path, so the
    token never enters the local configuration file.

    Args:
        config: Loaded InfluxDB configuration with the server ``url``.
        token: InfluxDB API token for the ``Authorization`` header.
        auth_mode: Label of the token kind, such as ``"operator-token"`` or ``"token"``.

    Returns:
        Normalized URL, token header, TLS context, and the given configuration.

    Raises:
        ValueError: If ``url`` is absent or not a URL.
    """

    url = config.get("url")
    if not isinstance(url, str) or not url:
        raise ValueError("url is required")
    return InfluxRequestContext(
        base_url=normalize_influxdb_base_url(url),
        config=config,
        headers={"Authorization": f"Token {token}"},
        auth_mode=auth_mode,
        ssl_context=build_ssl_context(config),
    )


def organization_query_params(config: dict[str, Any]) -> dict[str, str]:
    """Resolve organization query parameters from an InfluxDB configuration.

    Args:
        config: Loaded configuration with an ``org_id`` or ``org`` selection.

    Returns:
        Query parameters using the explicit organization ID when available, otherwise its name.

    Raises:
        ValueError: If neither a usable organization ID nor organization name is configured.
    """

    org_id = config.get("org_id")
    org = config.get("org")
    if isinstance(org_id, str) and not is_placeholder(org_id):
        return {"orgID": org_id}
    if isinstance(org, str) and not is_placeholder(org):
        return {"org": org}
    raise ValueError("InfluxDB config requires org_id or org for query inspection")


__all__ = [
    "INFLUXDB_CREDENTIALS_PATH",
    "InfluxRequestContext",
    "basic_auth_header",
    "build_auth_headers",
    "load_config",
    "load_request_context",
    "organization_query_params",
    "signin_session_headers",
    "token_request_context",
]
