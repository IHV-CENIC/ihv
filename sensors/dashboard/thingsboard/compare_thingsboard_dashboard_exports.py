#!/usr/bin/env python3
"""Compare tracked and live ThingsBoard dashboards on repo-controlled fields only."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from common.io.json_helpers import load_json_object, write_json
from sensors.dashboard.thingsboard.thingsboard_dashboard_payloads import (
    REPO_CONTROLLED_FIELDS as _REPO_CONTROLLED_FIELDS,
)


def repo_controlled_view(payload: dict[str, Any]) -> dict[str, Any]:
    """Return only the dashboard fields managed by the repository.

    Args:
        payload: Tracked or live ThingsBoard dashboard payload.

    Returns:
        Repository-controlled fields in stable key order.
    """
    return {
        field: payload.get(field)
        for field in sorted(_REPO_CONTROLLED_FIELDS)
        if field in payload
    }


def compare_dashboards(
    tracked_path: Path,
    live_path: Path,
) -> tuple[bool, dict[str, Any]]:
    """Compare two dashboard files on repository-controlled fields.

    Args:
        tracked_path: Checked-in dashboard export.
        live_path: Dashboard definition exported from ThingsBoard.

    Returns:
        Match status and a JSON-compatible comparison report.

    Raises:
        OSError: If either dashboard file cannot be read.
        ValueError: If either file does not contain a JSON object.
    """
    tracked = repo_controlled_view(load_json_object(tracked_path))
    live = repo_controlled_view(load_json_object(live_path))
    matches = tracked == live
    result = {
        "tracked": str(tracked_path),
        "live": str(live_path),
        "matches": matches,
    }
    if not matches:
        differing_fields = sorted(
            field for field in _REPO_CONTROLLED_FIELDS if tracked.get(field) != live.get(field)
        )
        result["differing_fields"] = differing_fields
    return matches, result


def main() -> int:
    """Parse CLI arguments and compare one tracked/live dashboard pair."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--tracked", required=True, type=Path)
    parser.add_argument("--live", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        matches, result = compare_dashboards(args.tracked, args.live)
    except (OSError, ValueError) as exc:
        print(f"Dashboard compare failed: {exc}", file=sys.stderr)
        return 1

    if matches:
        print(f"match: {args.tracked} == {args.live}")
    else:
        differing_fields = ", ".join(result["differing_fields"])
        print(
            f"mismatch: {args.tracked} != {args.live} ({differing_fields})",
            file=sys.stderr,
        )
    if args.output:
        write_json(args.output, result)
    return 0 if matches else 1


if __name__ == "__main__":
    raise SystemExit(main())
