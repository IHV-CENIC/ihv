"""Create, update, and publish the PurpleAir ThingsBoard dashboard."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError

from sensors.dashboard.purpleair.dashboard_chart_specs import DASHBOARD_TITLE
from sensors.dashboard.purpleair.dashboard_provisioning import provision_public_dashboard
from sensors.thingsboard.thingsboard_auth import load_authenticated_session
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from common.io.json_helpers import emit_json_report


DEFAULT_TEMPLATE = Path("sensors/dashboard/thingsboard/weather_station.json")
DEFAULT_OUTPUT = Path("sensors/dashboard/thingsboard/purpleair.json")
DEFAULT_RECONCILIATION = Path("tmp/tasks/sensors/purpleair/evidence/public_dashboard.json")


def main() -> int:
    """Preview or apply the public PurpleAir dashboard lifecycle.

    Returns:
        Zero after successful preview or application; one for a handled provisioning failure.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--reconciliation",
        type=Path,
        default=DEFAULT_RECONCILIATION,
    )
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if not args.apply:
        emit_json_report(
            {
                "apply": False,
                "dashboardTitle": DASHBOARD_TITLE,
                "dashboardPublic": True,
                "devicePublic": True,
                "template": str(args.template),
                "dashboardExport": str(args.output),
                "reconciliation": str(args.reconciliation),
            },
            sort_keys=False,
        )
        return 0

    try:
        report = provision_public_dashboard(
            load_authenticated_session(args.config),
            template_path=args.template,
            output_path=args.output,
            reconciliation_path=args.reconciliation,
            page_size=args.page_size,
        )
    except HTTPError as error:
        with error:
            body = error.read().decode("utf-8", errors="replace").strip()
        suffix = f" body={body}" if body else ""
        print(
            f"PurpleAir dashboard provisioning failed: HTTP {error.code}: "
            f"{error.reason}{suffix}",
            file=sys.stderr,
        )
        return 1
    except (OSError, ValueError) as error:
        print(f"PurpleAir dashboard provisioning failed: {error}", file=sys.stderr)
        return 1

    emit_json_report({**report, "apply": True}, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
