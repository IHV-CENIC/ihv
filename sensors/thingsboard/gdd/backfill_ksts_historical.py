"""Backfill NOAA KSTS daily climate summaries into the reference device."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from typing import Any

from sensors.thingsboard.gdd.daily_contract import (
    FIRST_GDD_SEASON_YEAR,
    KSTS_DEVICE_ID,
)
from sensors.thingsboard.gdd.ksts_archive_source import (
    archive_report,
    fetch_archive_range,
)
from sensors.thingsboard import thingsboard_reference_device as _reference_device
from sensors.thingsboard.thingsboard_auth import load_authenticated_session
from sensors.thingsboard.thingsboard_device_telemetry import upload_telemetry
from common.io.json_helpers import emit_json_report
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


DEFAULT_START_YEAR = FIRST_GDD_SEASON_YEAR


def main() -> int:
    """Download the official archive and optionally write it idempotently.

    Returns:
        Process-style success code after printing and optionally persisting the report.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-year", type=int, default=DEFAULT_START_YEAR)
    parser.add_argument("--end-year", type=int, default=datetime.now().year)
    parser.add_argument(
        "--config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.start_year < 1900:
        parser.error("--start-year must be at least 1900")
    if args.start_year > args.end_year:
        parser.error("--start-year must not be after --end-year")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")

    years = fetch_archive_range(args.start_year, args.end_year)
    records = [record for archive_year in years for record in archive_year.records]
    report: dict[str, Any] = archive_report(years)
    report.update(
        {
            "deviceId": KSTS_DEVICE_ID,
            "apply": args.apply,
            "written": 0,
        }
    )
    if args.apply:
        session = load_authenticated_session(args.config)
        report["written"] = upload_telemetry(
            thingsboard_url=session.base_url,
            access_token=_reference_device.access_token(
                session,
                current_device_id=KSTS_DEVICE_ID,
            ),
            records=records,
        )
    emit_json_report(
        report,
        output_path=args.report,
        create_parents=False,
        sort_keys=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
