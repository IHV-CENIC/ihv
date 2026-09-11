#!/usr/bin/env python3
"""Replace a live dashboard by current title while preserving its identity.

The shared dashboard reconciliation owner performs export loading and authenticated saves;
this command retains current-title selection, result policy, exact operator text, and the
fail-closed dashboard-ID safeguard while the shared command owner handles common flags, errors,
and output dispatch.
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


def _replace_from_args(args: argparse.Namespace) -> _DashboardCommandResult:
    """Run replacement policy from parsed arguments and prepare exact output.

    Args:
        args: Parsed replacement and shared dashboard command arguments.

    Returns:
        Replacement payload and its operator summary line.
    """

    result = replace_dashboard(
        config_path=args.config,
        current_title=args.current_title,
        dashboard_path=args.dashboard,
        page_size=args.page_size,
        replace_layout=args.replace_layout,
    )
    return _DashboardCommandResult(
        payload=result,
        output_lines=(
            f"{result['action']}: {result['previous_title']} -> {result['title']} "
            f"[{result['dashboard_id']}]",
        ),
    )


_parser = argparse.ArgumentParser()
_parser.add_argument("--current-title", required=True)
_parser.add_argument("--dashboard", required=True, type=Path)
main = _build_dashboard_command(
    _parser,
    _replace_from_args,
    failure_label="ThingsBoard dashboard replace",
)


if __name__ == "__main__":
    raise SystemExit(main())
