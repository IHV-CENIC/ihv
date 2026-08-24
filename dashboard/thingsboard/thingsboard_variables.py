#!/usr/bin/env python3
"""Collect a redacted inventory of live ThingsBoard dashboard variables and aliases."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dashboard.variable_inventory_command import (
    run_variable_inventory_cli as _run_variable_inventory_cli,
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
    fetch_all_dashboards as _fetch_all_dashboards,
)
from dashboard.thingsboard.thingsboard_variable_markdown import render_markdown
from dashboard.thingsboard.thingsboard_variable_inventory import collect_global_values
from dashboard.thingsboard.thingsboard_variable_summary import summarize_dashboard
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def collect_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect the redacted ThingsBoard variables inventory payload.

    Args:
        config_path: Credentials configuration used to authenticate once.
        page_size: Number of dashboard summaries to request per tenant page.

    Returns:
        Redacted dashboard-variable summaries and their global values.

    Raises:
        ValueError: If a dashboard page does not provide a list-shaped ``data`` field.
    """
    session = _load_authenticated_session(config_path)
    dashboards = _fetch_all_dashboards(session, page_size=page_size)

    summaries: list[dict[str, Any]] = []
    for dashboard in dashboards:
        current_dashboard_id = _dashboard_id_from_item(dashboard)
        if not current_dashboard_id:
            continue
        definition = _fetch_dashboard(session, dashboard_id=current_dashboard_id)
        summaries.append(summarize_dashboard(definition))

    return {
        "base_url": session.base_url,
        "auth_mode": session.auth_mode,
        "has_refresh_token": session.has_refresh_token,
        "dashboard_count": len(summaries),
        "global_values": collect_global_values(summaries),
        "dashboards": summaries,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ThingsBoard variable probe through the shared command owner.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero after a successful probe, or one after a handled collection failure.
    """

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default=THINGSBOARD_CREDENTIALS_PATH,
        type=Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    return _run_variable_inventory_cli(
        parser,
        lambda args: collect_inventory(args.config, args.page_size),
        render_markdown,
        failure_label="ThingsBoard variable probe",
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
