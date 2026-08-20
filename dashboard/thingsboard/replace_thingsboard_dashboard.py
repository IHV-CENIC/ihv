#!/usr/bin/env python3
"""Replace a live ThingsBoard dashboard matched by title with a checked-in export."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from scripts.json_helpers import load_json_object, write_json
from dashboard.thingsboard.thingsboard_dashboard_payloads import (
    dashboard_title as _dashboard_title,
)
from dashboard.thingsboard.thingsboard_dashboard_payloads import (
    prepare_dashboard_payload as _prepare_dashboard_payload,
)
from dashboard.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    dashboard_id_from_item as _dashboard_id_from_item,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    fetch_dashboard as _fetch_dashboard,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    find_dashboard_id_by_title as _find_dashboard_id_by_title,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    save_dashboard as _save_dashboard,
)
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def replace_dashboard(
    *,
    config_path: Path,
    current_title: str,
    dashboard_path: Path,
    page_size: int,
    replace_layout: bool = False,
) -> dict[str, Any]:
    """Update one live dashboard in place, even when its new export renames it.

    Args:
        config_path: Credentials configuration used to authenticate once.
        current_title: Exact live dashboard title to replace.
        dashboard_path: Checked-in replacement dashboard export.
        page_size: Number of dashboard summaries to request per lookup page.
        replace_layout: Allow a Weather Station replacement to change its saved widget layout.

    Returns:
        Redacted replacement result with old/new titles and dashboard ID.

    Raises:
        ValueError: If the live title or replacement title is missing, or the saved ID changes.
    """
    session = _load_authenticated_session(config_path)

    existing_id = _find_dashboard_id_by_title(
        session,
        title=current_title,
        page_size=page_size,
    )
    if existing_id is None:
        raise ValueError(f"Could not find an existing dashboard titled '{current_title}'")

    existing_dashboard = _fetch_dashboard(
        session,
        dashboard_id=existing_id,
    )
    dashboard = load_json_object(dashboard_path)
    saved = _save_dashboard(
        session,
        payload=_prepare_dashboard_payload(
            dashboard,
            existing_dashboard=existing_dashboard,
            preserve_live_weather_station_layout=not replace_layout,
        ),
    )
    saved_id = _dashboard_id_from_item(saved)
    if saved_id != existing_id:
        raise ValueError(
            "ThingsBoard returned a different dashboard ID after an in-place replace"
        )

    return {
        "title": _dashboard_title(dashboard),
        "previous_title": current_title,
        "dashboard_id": saved_id,
        "action": "updated",
        "source_file": str(dashboard_path),
    }


def main() -> int:
    """Parse CLI arguments and replace one live dashboard in place."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=THINGSBOARD_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--current-title", required=True)
    parser.add_argument("--dashboard", required=True, type=Path)
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--replace-layout", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        result = replace_dashboard(
            config_path=args.config,
            current_title=args.current_title,
            dashboard_path=args.dashboard,
            page_size=args.page_size,
            replace_layout=args.replace_layout,
        )
    except HTTPError as exc:
        with exc:
            body = exc.read().decode("utf-8", errors="replace").strip()
        suffix = f" body={body}" if body else ""
        print(
            f"ThingsBoard dashboard replace failed: HTTP {exc.code}: {exc.reason}{suffix}",
            file=sys.stderr,
        )
        return 1
    except (URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard dashboard replace failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"{result['action']}: {result['previous_title']} -> {result['title']} "
        f"[{result['dashboard_id']}]"
    )
    if args.output:
        write_json(args.output, result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
