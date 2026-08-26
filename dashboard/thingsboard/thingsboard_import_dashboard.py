#!/usr/bin/env python3
"""Apply create-or-replace-by-title policy to checked-in dashboard exports.

The shared dashboard reconciliation owner performs export loading and authenticated saves;
this command retains title existence policy, exact errors, result payloads, CLI flags, and
operator output.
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

    export = _load_dashboard_export(dashboard_path)
    title = export.title
    existing_id = _find_dashboard_id_by_title(
        session,
        title=title,
        page_size=page_size,
    )
    if existing_id and not replace_existing:
        raise ValueError(f"Dashboard '{title}' already exists in ThingsBoard ({existing_id})")
    saved_id = _save_dashboard_export(
        session,
        export,
        existing_dashboard_id=existing_id,
        preserve_live_weather_station_layout=not replace_layout,
    )
    if not isinstance(saved_id, str):
        raise ValueError(f"ThingsBoard did not return a dashboard ID for '{title}'")
    return {
        "title": title,
        "dashboard_id": saved_id,
        "action": "updated" if existing_id else "created",
        "source_file": str(export.source_path),
    }


def main() -> int:
    """Parse CLI arguments and import one or more dashboards."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=THINGSBOARD_CREDENTIALS_PATH,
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
        with exc:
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
