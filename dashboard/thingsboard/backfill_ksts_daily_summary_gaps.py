"""Fill missing KSTS reference days from official NCEI Daily Summaries."""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from dashboard.thingsboard.block_gdd_telemetry import ksts_daily_means_from_rows
from dashboard.thingsboard.hybrid_gdd_backfill import (
    AIR_TEMPERATURE_KEY,
    KSTS_DEVICE_ID,
    TIMEZONE,
    local_day_bounds,
)
from dashboard.thingsboard.ksts_daily_summary_gaps import (
    SOURCE_KEY,
    daily_summary_url,
    fetch_daily_summaries,
    missing_summary_records,
)
from dashboard.thingsboard import thingsboard_reference_device as _reference_device
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_device_telemetry import upload_telemetry
from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from scripts.json_helpers import write_json


DEFAULT_CONFIG = Path("dashboard/thingsboard-credentials.secret.yaml")


def _date_argument(value: str) -> date:
    """Parse one ISO date for argparse."""

    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from error


def _default_end_date() -> date:
    """Exclude the incomplete current local day."""

    return datetime.now(TIMEZONE).date() - timedelta(days=1)


def _readback_mismatches(
    session: ThingsBoardSession,
    *,
    records: list[dict[str, Any]],
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Verify exact temperatures and provenance fields for applied gap records."""

    if not records:
        return []
    start_ts, _ = local_day_bounds(start_date)
    _, end_ts = local_day_bounds(end_date)
    rows = fetch_timeseries_rows(
        session,
        device_id=KSTS_DEVICE_ID,
        keys=(AIR_TEMPERATURE_KEY, SOURCE_KEY),
        start_ts=start_ts,
        end_ts=end_ts,
        limit=1_000,
    )
    actual = {
        (key, row.get("ts")): row.get("value")
        for key, key_rows in rows.items()
        for row in key_rows
    }
    mismatches: list[dict[str, Any]] = []
    for record in records:
        for key, expected in record["values"].items():
            value = actual.get((key, record["ts"]))
            if isinstance(expected, str):
                matches = str(value) == expected
            else:
                try:
                    matches = float(value) == expected
                except (TypeError, ValueError):
                    matches = False
            if not matches:
                mismatches.append(
                    {
                        "key": key,
                        "ts": record["ts"],
                        "expected": expected,
                        "actual": value,
                    }
                )
    return mismatches


def main() -> int:
    """Preview or apply official daily summaries only where KSTS is absent.

    Returns:
        Zero after printing and optionally writing the gap-fill report.

    Raises:
        RuntimeError: If applied telemetry fails exact readback verification.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--end-date", type=_date_argument, default=_default_end_date())
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    start_date = date(args.end_date.year, 1, 1)
    if args.end_date >= datetime.now(TIMEZONE).date():
        parser.error("--end-date must be a complete day before today")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")

    session = load_authenticated_session(args.config)
    start_ts, _ = local_day_bounds(start_date)
    _, end_ts = local_day_bounds(args.end_date)
    current_rows = fetch_timeseries_rows(
        session,
        device_id=KSTS_DEVICE_ID,
        keys=(AIR_TEMPERATURE_KEY,),
        start_ts=start_ts,
        end_ts=end_ts,
        limit=100_000,
    ).get(AIR_TEMPERATURE_KEY, [])
    known_dates = set(
        ksts_daily_means_from_rows(
            current_rows,
            start_date=start_date,
            end_date=args.end_date,
        )
    )
    summaries = fetch_daily_summaries(start_date, args.end_date)
    records = missing_summary_records(summaries, known_dates=known_dates)
    report: dict[str, Any] = {
        "deviceId": KSTS_DEVICE_ID,
        "startDate": start_date.isoformat(),
        "endDate": args.end_date.isoformat(),
        "sourceUrl": daily_summary_url(start_date, args.end_date),
        "sourceRecords": len(summaries),
        "knownDatesBefore": len(known_dates),
        "gapRecords": [
            {
                "date": datetime.fromtimestamp(record["ts"] / 1000, tz=TIMEZONE)
                .date()
                .isoformat(),
                **record["values"],
            }
            for record in records
        ],
        "apply": args.apply,
        "written": 0,
        "readbackMismatches": None,
        "complete": False,
    }
    if args.apply and records:
        report["written"] = upload_telemetry(
            thingsboard_url=session.base_url,
            access_token=_reference_device.access_token(
                session,
                current_device_id=KSTS_DEVICE_ID,
            ),
            records=records,
        )
        mismatches = _readback_mismatches(
            session,
            records=records,
            start_date=start_date,
            end_date=args.end_date,
        )
        report["readbackMismatches"] = len(mismatches)
        if mismatches:
            report["failure"] = {"reason": "readback-mismatch", "examples": mismatches}
            if args.report is not None:
                write_json(args.report, report, create_parents=True)
            raise RuntimeError("KSTS daily-summary gap readback verification failed")
    report["complete"] = True
    if args.report is not None:
        write_json(args.report, report, create_parents=True)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
