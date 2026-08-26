#!/usr/bin/env python3
"""Replace a live dashboard by current title while preserving its identity.

The shared dashboard reconciliation owner performs export loading and authenticated saves;
this command retains current-title selection, exact errors, result payloads, CLI flags, and
the fail-closed dashboard-ID safeguard.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session as _load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_dashboard_reconciliation import (
    load_dashboard_export as _load_dashboard_export,
)
from dashboard.thingsboard.thingsboard_dashboard_reconciliation import (
    save_dashboard_export as _save_dashboard_export,
)
from dashboard.thingsboard.thingsboard_dashboards import (
    find_dashboard_id_by_title as _find_dashboard_id_by_title,
)
from scripts.json_helpers import write_json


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

    export = _load_dashboard_export(dashboard_path)
    saved_id = _save_dashboard_export(
        session,
        export,
        existing_dashboard_id=existing_id,
        preserve_live_weather_station_layout=not replace_layout,
    )
    if saved_id != existing_id:
        raise ValueError(
            "ThingsBoard returned a different dashboard ID after an in-place replace"
        )

    return {
        "title": export.title,
        "previous_title": current_title,
        "dashboard_id": saved_id,
        "action": "updated",
        "source_file": str(export.source_path),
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
