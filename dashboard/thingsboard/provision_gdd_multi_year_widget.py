"""Provision the tenant widget type used by the multi-year GDD comparison card."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard.gdd_multi_year_widget import widget_type_payload
from dashboard.thingsboard.thingsboard_api import (
    load_authenticated_session,
    session_request,
)
from scripts.json_helpers import write_json


def provision_widget_type(
    *,
    config_path: Path,
    apply: bool,
) -> dict[str, Any]:
    """Create or update the comparison widget type by its stable FQN."""

    payload = widget_type_payload()
    report: dict[str, Any] = {
        "fqn": payload["fqn"],
        "name": payload["name"],
        "apply": apply,
        "widgetTypeId": None,
    }
    if not apply:
        return report
    session = load_authenticated_session(config_path)
    saved = session_request(
        session,
        path="/api/widgetType?updateExistingByFqn=true",
        method="POST",
        payload=payload,
    )
    if not isinstance(saved, dict):
        raise ValueError("ThingsBoard widget-type save did not return an object")
    widget_id = saved.get("id")
    if isinstance(widget_id, dict):
        widget_id = widget_id.get("id")
    if not isinstance(widget_id, str) or not widget_id:
        raise ValueError("ThingsBoard widget-type save returned no widget ID")
    report["widgetTypeId"] = widget_id
    report["version"] = saved.get("version")
    report["verifiedFqn"] = saved.get("fqn")
    return report


def main() -> int:
    """Parse provisioning arguments and persist an optional durable report."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")
    report = provision_widget_type(config_path=args.config, apply=args.apply)
    if args.report is not None:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
