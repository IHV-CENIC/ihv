"""Fill missing KSTS reference days from official NCEI Daily Summaries."""

from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path
from typing import Any

from dashboard.thingsboard.block_gdd_telemetry import ksts_daily_means_from_rows
from dashboard.thingsboard.gdd_daily_contract import (
    AIR_TEMPERATURE_KEY,
    KSTS_DEVICE_ID,
    TIMEZONE,
    local_day_bounds,
)
from dashboard.thingsboard.gdd_cli_dates import (
    last_complete_vineyard_date,
    parse_iso_date_argument,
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
from scripts.json_helpers import emit_json_report, write_json
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


DEFAULT_CONFIG = THINGSBOARD_CREDENTIALS_PATH


def _value_matches(expected: Any, value: Any) -> bool:
    """Compare one read-back telemetry value against the value that was written.

    A provenance string must match exactly. A temperature is compared as a float,
    because ThingsBoard returns a numeric reading as a string.

    Args:
        expected: Value the record wrote.
        value: Value the read-back returned, or None when the key is absent.

    Returns:
        True when the stored value matches what was written.
    """

    if isinstance(expected, str):
        return str(value) == expected
    try:
        return float(value) == expected
    except (TypeError, ValueError):
        return False


def _readback_mismatches(
    session: ThingsBoardSession,
    *,
    records: list[dict[str, Any]],
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Verify exact temperatures and provenance fields for applied gap records.

    Args:
        session: Authenticated ThingsBoard session.
        records: Records that were written, keyed by timestamp and telemetry key.
        start_date: First day of the verified window.
        end_date: Last day of the verified window.

    Returns:
        One entry per key and timestamp whose stored value differs from what was
        written. An empty list means the write landed exactly.
    """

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
    return [
        {
            "key": key,
            "ts": record["ts"],
            "expected": expected,
            "actual": actual.get((key, record["ts"])),
        }
        for record in records
        for key, expected in record["values"].items()
        if not _value_matches(expected, actual.get((key, record["ts"])))
    ]


def _parse_args() -> argparse.Namespace:
    """Parse the season window and mutation options.

    Returns:
        The validated arguments. A window past the last complete vineyard day, or an
        apply with no report destination, exits through argparse.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--end-date",
        type=parse_iso_date_argument,
        default=last_complete_vineyard_date(),
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.end_date > last_complete_vineyard_date():
        parser.error("--end-date must be a complete day before today")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")
    return args


def _known_ksts_dates(
    session: ThingsBoardSession,
    *,
    start_date: date,
    end_date: date,
) -> set[date]:
    """Read the days KSTS already reports, so the fill touches only real gaps.

    Args:
        session: Authenticated ThingsBoard session.
        start_date: First day of the season.
        end_date: Last complete day of the season.

    Returns:
        Every day that already carries a KSTS daily mean.
    """

    start_ts, _ = local_day_bounds(start_date)
    _, end_ts = local_day_bounds(end_date)
    current_rows = fetch_timeseries_rows(
        session,
        device_id=KSTS_DEVICE_ID,
        keys=(AIR_TEMPERATURE_KEY,),
        start_ts=start_ts,
        end_ts=end_ts,
        limit=100_000,
    ).get(AIR_TEMPERATURE_KEY, [])
    return set(
        ksts_daily_means_from_rows(
            current_rows,
            start_date=start_date,
            end_date=end_date,
        )
    )


def _gap_report(
    summaries: Any,
    records: list[dict[str, Any]],
    *,
    start_date: date,
    end_date: date,
    known_dates: set[date],
    apply: bool,
) -> dict[str, Any]:
    """Build the credential-free gap-fill report before any write runs."""

    return {
        "deviceId": KSTS_DEVICE_ID,
        "startDate": start_date.isoformat(),
        "endDate": end_date.isoformat(),
        "sourceUrl": daily_summary_url(start_date, end_date),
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
        "apply": apply,
        "written": 0,
        "readbackMismatches": None,
        "complete": False,
    }


def _apply_gap_records(
    session: ThingsBoardSession,
    records: list[dict[str, Any]],
    report: dict[str, Any],
    report_path: Path | None,
    *,
    start_date: date,
    end_date: date,
) -> None:
    """Write the gap records and prove each one landed exactly.

    The report is persisted before the failure propagates, so an operator reading the
    report file learns which values disagreed.

    Args:
        session: Authenticated ThingsBoard session.
        records: Gap records to write.
        report: Report updated in place with the write and mismatch counts.
        report_path: Optional report destination.
        start_date: First day of the verified window.
        end_date: Last day of the verified window.

    Raises:
        RuntimeError: If any written value fails exact readback.
    """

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
        end_date=end_date,
    )
    report["readbackMismatches"] = len(mismatches)
    if mismatches:
        report["failure"] = {"reason": "readback-mismatch", "examples": mismatches}
        if report_path is not None:
            write_json(report_path, report, create_parents=True)
        raise RuntimeError("KSTS daily-summary gap readback verification failed")


def main() -> int:
    """Preview or apply official daily summaries only where KSTS is absent.

    Returns:
        Zero after printing and optionally writing the gap-fill report.

    Raises:
        RuntimeError: If applied telemetry fails exact readback verification.
    """

    args = _parse_args()
    start_date = date(args.end_date.year, 1, 1)
    session = load_authenticated_session(args.config)
    known_dates = _known_ksts_dates(session, start_date=start_date, end_date=args.end_date)
    summaries = fetch_daily_summaries(start_date, args.end_date)
    records = missing_summary_records(summaries, known_dates=known_dates)
    report = _gap_report(
        summaries,
        records,
        start_date=start_date,
        end_date=args.end_date,
        known_dates=known_dates,
        apply=args.apply,
    )
    if args.apply and records:
        _apply_gap_records(
            session,
            records,
            report,
            args.report,
            start_date=start_date,
            end_date=args.end_date,
        )
    report["complete"] = True
    emit_json_report(report, output_path=args.report, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
