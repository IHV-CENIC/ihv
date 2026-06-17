#!/usr/bin/env python3
"""Collect a redacted inventory of live ThingsBoard access and dashboards."""

from __future__ import annotations

import argparse
import json
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if __package__ in {None, ""}:
    from direct_script_bootstrap import bootstrap_repo_root

    bootstrap_repo_root()

from scripts.config_loading import build_ssl_context, load_config_section
from scripts.config_placeholders import is_placeholder
from scripts.json_helpers import write_json
from scripts.service_urls import normalize_thingsboard_base_url


@dataclass(frozen=True)
class ThingsBoardSession:
    """Authenticated ThingsBoard connection details for one CLI operation."""

    base_url: str
    headers: dict[str, str]
    ssl_context: ssl.SSLContext | None
    auth_mode: str
    has_refresh_token: bool


def load_config(path: Path) -> dict[str, Any]:
    """Load and return the ThingsBoard credentials/configuration section from YAML."""
    return load_config_section(path, "thingsboard")


def api_request(
    *,
    base_url: str,
    path: str,
    method: str,
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    payload: dict[str, Any] | None = None,
) -> Any:
    """Issue a ThingsBoard API request and decode any JSON response body."""
    data = None
    request_headers = {**headers}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request_headers.setdefault("Accept", "application/json")
    request = Request(
        f"{base_url}{path}",
        data=data,
        headers=request_headers,
        method=method,
    )
    with urlopen(request, context=ssl_context) as response:
        body = response.read().decode("utf-8")
    if not body:
        return None
    return json.loads(body)


def login_headers(
    *,
    base_url: str,
    config: dict[str, Any],
    ssl_context: ssl.SSLContext | None,
) -> tuple[dict[str, str], str, bool]:
    """Resolve the preferred authentication headers for ThingsBoard requests."""
    auth = config.get("auth") or {}
    api_key = auth.get("api_key")
    if isinstance(api_key, str) and not is_placeholder(api_key):
        return {"X-Authorization": f"ApiKey {api_key}"}, "api-key", False

    jwt_access_token = auth.get("jwt_access_token")
    if isinstance(jwt_access_token, str) and not is_placeholder(jwt_access_token):
        refresh = auth.get("jwt_refresh_token")
        return (
            {"X-Authorization": f"Bearer {jwt_access_token}"},
            "jwt-static",
            bool(isinstance(refresh, str) and not is_placeholder(refresh)),
        )

    username = auth.get("username")
    password = auth.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        raise ValueError(
            "Provide auth.api_key, auth.jwt_access_token, or auth.username/password"
        )
    if is_placeholder(username) or is_placeholder(password):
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


def fetch_current_user(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
) -> dict[str, Any]:
    """Fetch the current authenticated ThingsBoard user payload."""
    payload = api_request(
        base_url=base_url,
        path="/api/auth/user",
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard /api/auth/user did not return a user payload")
    return payload


def load_authenticated_session(config_path: Path) -> ThingsBoardSession:
    """Load config and authenticate one ThingsBoard session."""
    config = load_config(config_path)
    base_url = normalize_thingsboard_base_url(str(config.get("url", "")))
    ssl_context = build_ssl_context(config)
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


def fetch_dashboards(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    page_size: int,
    page: int = 0,
) -> dict[str, Any]:
    """Fetch the first page of tenant dashboards from ThingsBoard."""
    query = urlencode({"pageSize": page_size, "page": page})
    payload = api_request(
        base_url=base_url,
        path=f"/api/tenant/dashboards?{query}",
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard dashboard list did not return a page payload")
    return payload


def entity_id_from_value(raw_value: object) -> str | None:
    """Normalize a nested or flat ThingsBoard entity ID into one string value."""
    if isinstance(raw_value, dict):
        raw_value = raw_value.get("id")
    return raw_value if isinstance(raw_value, str) and raw_value else None


def dashboard_id_from_item(item: dict[str, Any]) -> str | None:
    """Extract a dashboard UUID from a summary or full dashboard payload."""
    return entity_id_from_value(item.get("id"))


def fetch_dashboard(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    dashboard_id: str,
) -> dict[str, Any]:
    """Fetch one ThingsBoard dashboard payload by ID."""
    payload = api_request(
        base_url=base_url,
        path=f"/api/dashboard/{dashboard_id}",
        method="GET",
        headers=headers,
        ssl_context=ssl_context,
    )
    if not isinstance(payload, dict):
        raise ValueError(f"ThingsBoard dashboard {dashboard_id} did not return JSON")
    return payload


def collect_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect a redacted ThingsBoard auth and dashboard inventory payload."""
    session = load_authenticated_session(config_path)

    user = fetch_current_user(
        base_url=session.base_url,
        headers=session.headers,
        ssl_context=session.ssl_context,
    )

    inventory: dict[str, Any] = {
        "base_url": session.base_url,
        "auth_mode": session.auth_mode,
        "has_refresh_token": session.has_refresh_token,
        "current_user": {
            "email": user.get("email"),
            "authority": user.get("authority"),
            "tenant_id": entity_id_from_value(user.get("tenantId")),
            "customer_id": entity_id_from_value(user.get("customerId")),
        },
    }

    try:
        dashboards = fetch_dashboards(
            base_url=session.base_url,
            headers=session.headers,
            ssl_context=session.ssl_context,
            page_size=page_size,
        )
    except HTTPError as exc:
        inventory["dashboards"] = {
            "fetch_error": f"HTTP {exc.code}: {exc.reason}",
        }
        return inventory

    dashboard_data = dashboards.get("data") or []
    inventory["dashboards"] = {
        "count": len(dashboard_data),
        "items": [
            {
                "title": dashboard.get("title"),
                "id": dashboard_id_from_item(dashboard),
            }
            for dashboard in dashboard_data
        ],
    }
    return inventory


def print_summary(inventory: dict[str, Any]) -> None:
    """Print a short human-readable summary of the collected ThingsBoard inventory."""
    print(f"ThingsBoard base URL: {inventory['base_url']}")
    print(f"Auth mode: {inventory['auth_mode']}")
    current_user = inventory["current_user"]
    print(f"Current user: {current_user.get('email')}")
    print(f"Authority: {current_user.get('authority')}")
    dashboards = inventory.get("dashboards") or {}
    fetch_error = dashboards.get("fetch_error")
    if fetch_error:
        print(f"Dashboard list: {fetch_error}")
        return
    print(f"Dashboard count: {dashboards.get('count', 0)}")
    for item in dashboards.get("items", []):
        print(f"- {item.get('title')} [{item.get('id')}]")


def main() -> int:
    """Run the CLI inventory probe and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/thingsboard-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        inventory = collect_inventory(args.config, args.page_size)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard inventory probe failed: {exc}", file=sys.stderr)
        return 1

    print_summary(inventory)
    if args.output:
        write_json(args.output, inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
