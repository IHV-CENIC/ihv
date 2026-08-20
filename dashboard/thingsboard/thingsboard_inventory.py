#!/usr/bin/env python3
"""Coordinate the redacted ThingsBoard access and dashboard-inventory CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from scripts.json_helpers import write_json
from dashboard.thingsboard.thingsboard_entities import (
    entity_id_from_value as _entity_id_from_value,
)
from dashboard.thingsboard.thingsboard_auth import fetch_current_user as _fetch_current_user
from dashboard.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    dashboard_id_from_item as _dashboard_id_from_item,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    fetch_all_dashboards as _fetch_all_dashboards,
)
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def collect_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect a redacted ThingsBoard auth and dashboard inventory payload.

    Args:
        config_path: Credentials configuration used to authenticate once.
        page_size: Number of dashboard summaries to request per tenant page.

    Returns:
        Redacted connection, current-user, and dashboard-summary inventory.
    """
    session = _load_authenticated_session(config_path)

    user = _fetch_current_user(session)

    inventory: dict[str, Any] = {
        "base_url": session.base_url,
        "auth_mode": session.auth_mode,
        "has_refresh_token": session.has_refresh_token,
        "current_user": {
            "email": user.get("email"),
            "authority": user.get("authority"),
            "tenant_id": _entity_id_from_value(user.get("tenantId")),
            "customer_id": _entity_id_from_value(user.get("customerId")),
        },
    }

    try:
        dashboards = _fetch_all_dashboards(session, page_size=page_size)
    except HTTPError as exc:
        inventory["dashboards"] = {
            "fetch_error": f"HTTP {exc.code}: {exc.reason}",
        }
        return inventory

    inventory["dashboards"] = {
        "count": len(dashboards),
        "items": [
            {
                "title": dashboard.get("title"),
                "id": _dashboard_id_from_item(dashboard),
            }
            for dashboard in dashboards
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
        default=THINGSBOARD_CREDENTIALS_PATH,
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


__all__ = ["collect_inventory", "print_summary"]


if __name__ == "__main__":
    raise SystemExit(main())
