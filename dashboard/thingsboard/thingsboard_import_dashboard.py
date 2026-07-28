#!/usr/bin/env python3
"""Import dashboard exports through one authenticated ThingsBoard session."""

from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from scripts.json_helpers import load_json_object, write_json
from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession as _ThingsBoardSession,
    load_authenticated_session as _load_authenticated_session,
    session_request as _session_request,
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
WEATHER_STATION_TITLE = "Weather Station"
LAYOUT_FIELDS = ("sizeX", "sizeY", "mobileHeight", "row", "col")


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
    session: _ThingsBoardSession,
    *,
    title: str,
    page_size: int,
) -> str | None:
    """Find an existing dashboard UUID by exact title across dashboard pages.

    Args:
        session: Authenticated ThingsBoard connection for every page request.
        title: Exact dashboard title to find.
        page_size: Number of dashboard summaries to request per page.

    Returns:
        Matching dashboard ID, or ``None`` when the tenant has no exact title match.

    Raises:
        ValueError: If a dashboard page does not provide a list-shaped ``data`` field.
    """
    page = 0
    while True:
        payload = _fetch_dashboards(
            session,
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


def preserve_weather_station_layout(
    payload: dict[str, Any], existing_dashboard: dict[str, Any]
) -> None:
    """Carry live Weather Station coordinates through routine content revisions."""

    configuration = payload.get("configuration")
    live_configuration = existing_dashboard.get("configuration")
    if not isinstance(configuration, dict) or not isinstance(live_configuration, dict):
        return
    try:
        layouts = configuration["states"]["default"]["layouts"]["main"]["widgets"]
        live_layouts = live_configuration["states"]["default"]["layouts"]["main"]["widgets"]
    except KeyError:
        return
    widgets = configuration.get("widgets")
    if not all(isinstance(value, dict) for value in (layouts, live_layouts, widgets)):
        return
    for widget_id, widget in widgets.items():
        live_layout = live_layouts.get(widget_id)
        if not isinstance(live_layout, dict):
            continue
        layouts[widget_id] = copy.deepcopy(live_layout)
        for field in LAYOUT_FIELDS:
            if field in live_layout:
                widget[field] = copy.deepcopy(live_layout[field])


def prepare_dashboard_payload(
    dashboard: dict[str, Any],
    *,
    existing_dashboard: dict[str, Any] | None,
    preserve_live_weather_station_layout: bool = True,
) -> dict[str, Any]:
    """Create or update payload while preserving live-only fields on updates."""
    if existing_dashboard is not None:
        payload = copy.deepcopy(existing_dashboard)
        for field in REPO_CONTROLLED_FIELDS:
            if field in dashboard:
                payload[field] = copy.deepcopy(dashboard[field])
        if (
            preserve_live_weather_station_layout
            and dashboard_title(dashboard) == WEATHER_STATION_TITLE
        ):
            preserve_weather_station_layout(payload, existing_dashboard)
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
    session: _ThingsBoardSession,
    *,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create or update a dashboard via the ThingsBoard dashboard API.

    Args:
        session: Authenticated ThingsBoard connection for the write request.
        payload: Create or update payload accepted by the dashboard API.

    Returns:
        Object-shaped saved dashboard payload.

    Raises:
        ValueError: If ThingsBoard does not return an object-shaped saved dashboard.
    """
    saved = _session_request(
        session,
        path="/api/dashboard",
        method="POST",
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
    replace_layout: bool = False,
) -> dict[str, Any]:
    """Import one dashboard export into the live tenant.

    Args:
        config_path: Credentials configuration used to authenticate once.
        dashboard_path: Checked-in dashboard export to create or update.
        replace_existing: Whether an exact title match may be updated in place.
        replace_layout: Allow a Weather Station import to replace its saved widget layout.
        page_size: Number of dashboard summaries to request per lookup page.

    Returns:
        Redacted import result with title, ID, action, and source path.

    Raises:
        ValueError: If the export is malformed, already exists without replacement, or the
            dashboard API does not return an ID.
    """
    session = _load_authenticated_session(config_path)

    dashboard = load_json_object(dashboard_path)
    title = dashboard_title(dashboard)
    existing_id = find_dashboard_id_by_title(
        session,
        title=title,
        page_size=page_size,
    )
    existing_dashboard: dict[str, Any] | None = None
    if existing_id and not replace_existing:
        raise ValueError(f"Dashboard '{title}' already exists in ThingsBoard ({existing_id})")
    if existing_id and replace_existing:
        existing_dashboard = _fetch_dashboard(
            session,
            dashboard_id=existing_id,
        )

    saved = save_dashboard(
        session,
        payload=prepare_dashboard_payload(
            dashboard,
            existing_dashboard=existing_dashboard,
            preserve_live_weather_station_layout=not replace_layout,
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
    parser.add_argument(
        "--replace-layout",
        action="store_true",
        help="Replace the saved Weather Station widget layout (normally preserved).",
    )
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
                replace_layout=args.replace_layout,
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
