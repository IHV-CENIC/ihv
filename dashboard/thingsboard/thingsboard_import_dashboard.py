#!/usr/bin/env python3
"""Import one or more ThingsBoard dashboard exports into the live tenant."""

from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

if __package__ in {None, ""}:
    from direct_script_bootstrap import bootstrap_repo_root

    bootstrap_repo_root()

from scripts.json_helpers import load_json_object, write_json
from dashboard.thingsboard.thingsboard_api import api_request as _api_request
from dashboard.thingsboard.thingsboard_api import (
    load_authenticated_session as _load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    dashboard_id_from_item as _dashboard_id_from_item,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    fetch_dashboard as _fetch_dashboard,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    fetch_dashboards as _fetch_dashboards,
)


SYSTEM_ASSIGNED_FIELDS = {
    "assignedCustomers",
    "createdTime",
    "customerId",
    "publicCustomerId",
    "tenantId",
}

REPO_CONTROLLED_FIELDS = {
    "configuration",
    "image",
    "mobileHide",
    "mobileOrder",
    "name",
    "resources",
    "title",
}


def dashboard_title(payload: dict[str, Any]) -> str:
    """Return the dashboard title used for create/update matching."""
    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Dashboard payload is missing a non-empty title")
    return title.strip()


def find_dashboard_id_in_page(items: list[dict[str, Any]], title: str) -> str | None:
    """Find a dashboard ID in one page of dashboard summaries by exact title."""
    for item in items:
        item_title = item.get("title")
        if isinstance(item_title, str) and item_title == title:
            return _dashboard_id_from_item(item)
    return None


def find_dashboard_id_by_title(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: Any,
    title: str,
    page_size: int,
) -> str | None:
    """Find an existing dashboard UUID by exact title across dashboard pages."""
    page = 0
    while True:
        payload = _fetch_dashboards(
            base_url=base_url,
            headers=headers,
            ssl_context=ssl_context,
            page_size=page_size,
            page=page,
        )
        data = payload.get("data")
        if not isinstance(data, list):
            raise ValueError("ThingsBoard dashboard page is missing data")
        dashboard_id = find_dashboard_id_in_page(
            [item for item in data if isinstance(item, dict)],
            title,
        )
        if dashboard_id is not None:
            return dashboard_id
        has_next = payload.get("hasNext")
        if has_next is False or len(data) < page_size:
            return None
        page += 1


def prepare_dashboard_payload(
    dashboard: dict[str, Any],
    *,
    existing_dashboard: dict[str, Any] | None,
) -> dict[str, Any]:
    """Create or update payload while preserving live-only fields on updates."""
    if existing_dashboard is not None:
        payload = copy.deepcopy(existing_dashboard)
        for field in REPO_CONTROLLED_FIELDS:
            if field in dashboard:
                payload[field] = copy.deepcopy(dashboard[field])
        if "name" not in payload:
            payload["name"] = dashboard_title(dashboard)
        return payload

    payload = copy.deepcopy(dashboard)
    for field in SYSTEM_ASSIGNED_FIELDS:
        payload.pop(field, None)
    payload.pop("id", None)
    if "name" not in payload:
        payload["name"] = dashboard_title(payload)
    return payload


def save_dashboard(
    *,
    base_url: str,
    headers: dict[str, str],
    ssl_context: Any,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create or update a dashboard via the ThingsBoard dashboard API."""
    saved = _api_request(
        base_url=base_url,
        path="/api/dashboard",
        method="POST",
        headers=headers,
        ssl_context=ssl_context,
        payload=payload,
    )
    if not isinstance(saved, dict):
        raise ValueError("ThingsBoard dashboard save did not return JSON")
    return saved


def import_dashboard(
    *,
    config_path: Path,
    dashboard_path: Path,
    replace_existing: bool,
    page_size: int,
) -> dict[str, Any]:
    """Import one dashboard export into the live tenant."""
    session = _load_authenticated_session(config_path)

    dashboard = load_json_object(dashboard_path)
    title = dashboard_title(dashboard)
    existing_id = find_dashboard_id_by_title(
        base_url=session.base_url,
        headers=session.headers,
        ssl_context=session.ssl_context,
        title=title,
        page_size=page_size,
    )
    existing_dashboard: dict[str, Any] | None = None
    if existing_id and not replace_existing:
        raise ValueError(f"Dashboard '{title}' already exists in ThingsBoard ({existing_id})")
    if existing_id and replace_existing:
        existing_dashboard = _fetch_dashboard(
            base_url=session.base_url,
            headers=session.headers,
            ssl_context=session.ssl_context,
            dashboard_id=existing_id,
        )

    saved = save_dashboard(
        base_url=session.base_url,
        headers=session.headers,
        ssl_context=session.ssl_context,
        payload=prepare_dashboard_payload(
            dashboard,
            existing_dashboard=existing_dashboard,
        ),
    )
    saved_id = _dashboard_id_from_item(saved)
    if not isinstance(saved_id, str):
        raise ValueError(f"ThingsBoard did not return a dashboard ID for '{title}'")
    return {
        "title": title,
        "dashboard_id": saved_id,
        "action": "updated" if existing_id else "created",
        "source_file": str(dashboard_path),
    }


def main() -> int:
    """Parse CLI arguments and import one or more dashboards."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/thingsboard-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument(
        "--dashboard",
        action="append",
        required=True,
        type=Path,
        help="Path to a dashboard export JSON file. Repeat to import multiple dashboards.",
    )
    parser.add_argument("--replace-existing", action="store_true")
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    results: list[dict[str, Any]] = []
    try:
        for dashboard_path in args.dashboard:
            result = import_dashboard(
                config_path=args.config,
                dashboard_path=dashboard_path,
                replace_existing=args.replace_existing,
                page_size=args.page_size,
            )
            results.append(result)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace").strip()
        suffix = f" body={body}" if body else ""
        print(
            f"ThingsBoard dashboard import failed: HTTP {exc.code}: {exc.reason}{suffix}",
            file=sys.stderr,
        )
        return 1
    except (URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard dashboard import failed: {exc}", file=sys.stderr)
        return 1

    for result in results:
        print(f"{result['action']}: {result['title']} [{result['dashboard_id']}]")
    if args.output:
        write_json(args.output, results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
