#!/usr/bin/env python3
"""Collect a redacted inventory of live ThingsBoard dashboard variables and aliases."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

if __package__ in {None, ""}:
    from direct_script_bootstrap import bootstrap_repo_root

    bootstrap_repo_root()

from scripts.json_helpers import write_json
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
from dashboard.thingsboard.thingsboard_variable_markdown import render_markdown
from dashboard.thingsboard.thingsboard_variable_summary import (
    collect_global_values,
    summarize_dashboard,
)


def collect_inventory(config_path: Path, page_size: int) -> dict[str, Any]:
    """Collect the redacted ThingsBoard variables inventory payload."""
    session = _load_authenticated_session(config_path)
    dashboard_page = _fetch_dashboards(
        base_url=session.base_url,
        headers=session.headers,
        ssl_context=session.ssl_context,
        page_size=page_size,
    )
    dashboards = dashboard_page.get("data")
    if not isinstance(dashboards, list):
        raise ValueError("ThingsBoard dashboard list payload is missing data")

    summaries: list[dict[str, Any]] = []
    for dashboard in dashboards:
        current_dashboard_id = _dashboard_id_from_item(dashboard)
        if not current_dashboard_id:
            continue
        definition = _fetch_dashboard(
            base_url=session.base_url,
            headers=session.headers,
            ssl_context=session.ssl_context,
            dashboard_id=current_dashboard_id,
        )
        summaries.append(summarize_dashboard(definition))

    return {
        "base_url": session.base_url,
        "auth_mode": session.auth_mode,
        "has_refresh_token": session.has_refresh_token,
        "dashboard_count": len(summaries),
        "global_values": collect_global_values(summaries),
        "dashboards": summaries,
    }


def main() -> int:
    """Run the CLI variable probe and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/thingsboard-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument("--page-size", default=100, type=int)
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--variables-output", type=Path)
    args = parser.parse_args()

    try:
        inventory = collect_inventory(args.config, args.page_size)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard variable probe failed: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        write_json(args.json_output, inventory)
    rendered = render_markdown(inventory)
    if args.variables_output:
        args.variables_output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
