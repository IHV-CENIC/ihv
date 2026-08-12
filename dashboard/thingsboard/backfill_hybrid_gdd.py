"""Backfill 2026 ATMOS GDD, using KSTS only when ATMOS temperature is missing.

The command composes pure hybrid-GDD planning with the shared ThingsBoard telemetry-write
owner, then persists an optional audit report for dry-run or applied execution.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from dashboard.thingsboard.gdd_daily_contract import (
    ATMOS41_DEVICE_ID,
    KSTS_DEVICE_ID,
    TIMEZONE,
)
from dashboard.thingsboard.hybrid_gdd_backfill import collect_hybrid_temperatures
from dashboard.thingsboard.hybrid_gdd_records import (
    CUMULATIVE_GDD_KEY,
    DAILY_GDD_KEY,
    MEAN_TEMPERATURE_KEY,
    TEMPERATURE_SOURCE_KEY,
    build_hybrid_records,
    build_ksts_gdd_records,
)
from dashboard.thingsboard.ksts_archive_normalization import (
    KSTS_CUMULATIVE_GDD_KEY,
    KSTS_DAILY_GDD_KEY,
)
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries as _write_batch_with_retries,
)
from scripts.json_helpers import write_json


DEFAULT_START_DATE = date(2026, 1, 1)
ATMOS_WRITE_PATH = f"/api/plugins/telemetry/DEVICE/{ATMOS41_DEVICE_ID}/timeseries/ANY"
KSTS_WRITE_PATH = f"/api/plugins/telemetry/DEVICE/{KSTS_DEVICE_ID}/timeseries/ANY"


def _date_argument(value: str) -> date:
    """Parse an ISO calendar date for argparse."""

    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from error


def _default_end_date() -> date:
    """Avoid publishing an incomplete current-day GDD value."""

    return datetime.now(TIMEZONE).date() - timedelta(days=1)


def main() -> int:
    """Build the auditable gap-filled series and optionally write it to ATMOS."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", type=_date_argument, default=DEFAULT_START_DATE)
    parser.add_argument("--end-date", type=_date_argument, default=_default_end_date())
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--skip-ksts-write",
        action="store_true",
        help=(
            "Write only corrected ATMOS telemetry when KSTS GDD is owned by the archive "
            "import."
        ),
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.start_date > args.end_date:
        parser.error("--start-date must not be after --end-date")
    if args.start_date.year != args.end_date.year:
        parser.error("one run must stay within a single calendar year")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")

    session = load_authenticated_session(args.config)
    temperatures = collect_hybrid_temperatures(
        session,
        start_date=args.start_date,
        end_date=args.end_date,
    )
    records, ksts_filled_dates, unresolved_dates = build_hybrid_records(temperatures)
    ksts_records, ksts_unresolved_dates = build_ksts_gdd_records(
        (day, ksts_temperature) for day, _atmos_temperature, ksts_temperature in temperatures
    )
    sources = Counter(str(record["values"][TEMPERATURE_SOURCE_KEY]) for record in records)
    report: dict[str, Any] = {
        "deviceId": ATMOS41_DEVICE_ID,
        "startDate": args.start_date.isoformat(),
        "endDate": args.end_date.isoformat(),
        "daysConsidered": (args.end_date - args.start_date).days + 1,
        "records": len(records),
        "sourceCounts": dict(sorted(sources.items())),
        "kstsFilledDates": ksts_filled_dates,
        "unresolvedDates": unresolved_dates,
        "keys": [
            DAILY_GDD_KEY,
            CUMULATIVE_GDD_KEY,
            MEAN_TEMPERATURE_KEY,
            TEMPERATURE_SOURCE_KEY,
        ],
        "kstsDeviceId": KSTS_DEVICE_ID,
        "kstsRecords": len(ksts_records),
        "kstsCumulativeEndDate": (
            datetime.fromtimestamp(ksts_records[-1]["ts"] / 1000, tz=TIMEZONE)
            .date()
            .isoformat()
            if ksts_records
            else None
        ),
        "kstsUnresolvedDates": ksts_unresolved_dates,
        "kstsKeys": [KSTS_DAILY_GDD_KEY, KSTS_CUMULATIVE_GDD_KEY],
        "baseTemperatureC": 10.0,
        "apply": args.apply,
        "skipKstsWrite": args.skip_ksts_write,
        "written": 0,
        "kstsWritten": 0,
    }
    if args.apply and records:
        retries, failure = _write_batch_with_retries(
            session,
            path=ATMOS_WRITE_PATH,
            batch=records,
            max_attempts=3,
            retry_delay_seconds=1.0,
        )
        report["writeRetries"] = retries
        if failure is not None:
            raise RuntimeError(f"hybrid GDD telemetry write failed: {failure}")
        report["written"] = len(records)
    if args.apply and ksts_records and not args.skip_ksts_write:
        retries, failure = _write_batch_with_retries(
            session,
            path=KSTS_WRITE_PATH,
            batch=ksts_records,
            max_attempts=3,
            retry_delay_seconds=1.0,
        )
        report["kstsWriteRetries"] = retries
        if failure is not None:
            raise RuntimeError(f"KSTS GDD telemetry write failed: {failure}")
        report["kstsWritten"] = len(ksts_records)
    if args.report is not None:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
