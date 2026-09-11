#!/usr/bin/env python3
"""Apply create-or-replace-by-title policy to checked-in dashboard exports.

The shared dashboard reconciliation owner performs export loading and authenticated saves;
this command retains title existence and multi-import policy, result shape, and exact operator
text while the shared command owner handles common flags, errors, and output dispatch.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_command import (
    DashboardCommandResult as _DashboardCommandResult,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_command import (
    build_dashboard_command as _build_dashboard_command,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_reconciliation import (
    load_dashboard_export as _load_dashboard_export,
)
from sensors.dashboard.thingsboard.thingsboard_dashboard_reconciliation import (
    save_dashboard_export as _save_dashboard_export,
)
from sensors.dashboard.thingsboard.thingsboard_dashboards import (
    find_dashboard_id_by_title as _find_dashboard_id_by_title,
)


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


def _import_from_args(args: argparse.Namespace) -> _DashboardCommandResult:
    """Run multi-import policy from parsed arguments and prepare exact output.

    Args:
        args: Parsed import and shared dashboard command arguments.

    Returns:
        Ordered import payloads and their operator summary lines.
    """

    results: list[dict[str, Any]] = []
    for dashboard_path in args.dashboard:
        result = import_dashboard(
            config_path=args.config,
            dashboard_path=dashboard_path,
            replace_existing=args.replace_existing,
            page_size=args.page_size,
            replace_layout=args.replace_layout,
        )
        results.append(result)
    return _DashboardCommandResult(
        payload=results,
        output_lines=tuple(
            f"{result['action']}: {result['title']} [{result['dashboard_id']}]"
            for result in results
        ),
    )


_parser = argparse.ArgumentParser()
_parser.add_argument(
    "--dashboard",
    action="append",
    required=True,
    type=Path,
    help="Path to a dashboard export JSON file. Repeat to import multiple dashboards.",
)
_parser.add_argument("--replace-existing", action="store_true")
main = _build_dashboard_command(
    _parser,
    _import_from_args,
    failure_label="ThingsBoard dashboard import",
    replace_layout_help=(
        "Replace the saved Weather Station widget layout (normally preserved)."
    ),
)


if __name__ == "__main__":
    raise SystemExit(main())
