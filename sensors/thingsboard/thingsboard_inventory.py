#!/usr/bin/env python3
"""Coordinate the redacted ThingsBoard access and dashboard-inventory CLI."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any
from urllib.error import HTTPError

from sensors.inventory.inventory_command import (
    add_inventory_config_argument as _add_inventory_config_argument,
)
from sensors.inventory.inventory_command import (
    build_summary_inventory_command as _build_summary_inventory_command,
)
from sensors.thingsboard.thingsboard_entities import (
    entity_id_from_item as _entity_id_from_item,
)
from sensors.thingsboard.thingsboard_entities import (
    entity_id_from_value as _entity_id_from_value,
)
from sensors.thingsboard.thingsboard_auth import fetch_current_user as _fetch_current_user
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from sensors.dashboard.thingsboard.thingsboard_dashboards import (
    fetch_all_dashboards as _fetch_all_dashboards,
)
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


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
                "id": _entity_id_from_item(dashboard),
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


_parser = argparse.ArgumentParser()
_add_inventory_config_argument(
    _parser,
    default=THINGSBOARD_CREDENTIALS_PATH,
)
_parser.add_argument("--page-size", default=100, type=int)
main = _build_summary_inventory_command(
    _parser,
    lambda args: collect_inventory(args.config, args.page_size),
    lambda inventory: print_summary(inventory),
    failure_label="ThingsBoard inventory probe",
)


__all__ = ["collect_inventory", "print_summary"]


if __name__ == "__main__":
    raise SystemExit(main())
