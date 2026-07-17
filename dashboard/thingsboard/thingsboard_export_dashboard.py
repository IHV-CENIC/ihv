#!/usr/bin/env python3
"""Export a live ThingsBoard dashboard definition by ID."""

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
    fetch_dashboard as _fetch_dashboard,
)


def export_dashboard(config_path: Path, dashboard_id: str) -> dict[str, Any]:
    """Fetch one live ThingsBoard dashboard definition by dashboard ID."""
    session = _load_authenticated_session(config_path)
    return _fetch_dashboard(
        base_url=session.base_url,
        headers=session.headers,
        ssl_context=session.ssl_context,
        dashboard_id=dashboard_id,
    )


def main() -> int:
    """Parse CLI arguments, export the dashboard JSON, and write it to disk."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/thingsboard-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument("--dashboard-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    try:
        payload = export_dashboard(args.config, args.dashboard_id)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"ThingsBoard dashboard export failed: {exc}", file=sys.stderr)
        return 1

    write_json(args.output, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
