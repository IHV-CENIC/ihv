"""Materialize corrected block, slope-air, and quad-soil GDD telemetry.

Credential-free evidence construction belongs to
:mod:`dashboard.thingsboard.block_gdd_reporting`; this command owns live collection, optional
writes, exact readback verification, report persistence, and CLI orchestration.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any, NoReturn

from dashboard.thingsboard.block_gdd_plan import build_block_gdd_plan
from dashboard.thingsboard.block_gdd_reporting import build_block_gdd_report
from dashboard.thingsboard.block_gdd_sources import resolve_block_gdd_sources
from dashboard.thingsboard.block_gdd_telemetry import (
    collect_daily_means,
    verify_plan_readback,
)
from dashboard.thingsboard.gdd_daily_contract import iter_dates
from dashboard.thingsboard.gdd_cli_dates import (
    last_complete_vineyard_date,
    parse_iso_date_argument,
)
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries,
)
from scripts.json_helpers import emit_json_report, load_json_object, write_json
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


DEFAULT_CONFIG = THINGSBOARD_CREDENTIALS_PATH
DEFAULT_MAPPING = Path("dashboard/device_block_map.json")
DEFAULT_TELEMETRY_INVENTORY = Path("dashboard/thingsboard/thingsboard_telemetry_keys.json")


def _persist_report(path: Path | None, report: dict[str, Any]) -> None:
    """Write an optional report after each meaningful execution stage."""

    if path is not None:
        write_json(path, report, create_parents=True)


def _fail(
    report: dict[str, Any],
    report_path: Path | None,
    *,
    failure: dict[str, Any],
    message: str,
) -> NoReturn:
    """Record why the run stopped, persist the report, and raise.

    The report is written before the error propagates, so an operator reading the
    report file learns the reason without having to recover the command's output.

    Args:
        report: Report accumulated so far, updated in place.
        report_path: Optional report destination.
        failure: Credential-free failure evidence.
        message: Operator-facing reason.

    Raises:
        RuntimeError: Always, carrying `message`.
    """

    report["failure"] = failure
    _persist_report(report_path, report)
    raise RuntimeError(message)


def _parse_args() -> argparse.Namespace:
    """Parse the season window, source paths, and mutation options.

    Returns:
        The validated command arguments. A window that runs past the last complete
        vineyard day, or an apply with no report destination, exits through argparse.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument(
        "--telemetry-inventory",
        type=Path,
        default=DEFAULT_TELEMETRY_INVENTORY,
    )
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


def _write_plan_records(
    session: Any, plan: Any, report: dict[str, Any], path: Path | None
) -> None:
    """Write each device's records, persisting progress after every device.

    The report is persisted after each device, so an interrupted run still records
    which devices already landed.

    Args:
        session: Authenticated ThingsBoard session.
        plan: Season plan holding the per-device records.
        report: Report updated in place with the written totals.
        path: Optional report destination.

    Raises:
        RuntimeError: If a device's records keep failing after every retry.
    """

    for device_id, records in plan.records_by_device.items():
        retries, failure = write_batch_with_retries(
            session,
            path=f"/api/plugins/telemetry/DEVICE/{device_id}/timeseries/ANY",
            batch=records,
            max_attempts=3,
            retry_delay_seconds=1.0,
        )
        if failure is not None:
            _fail(
                report,
                path,
                failure={
                    "reason": "telemetry-write-failed",
                    "deviceId": device_id,
                    "retries": retries,
                    "error": failure,
                },
                message=f"Block GDD write failed for {device_id}: {failure}",
            )
        report["writtenDevices"] += 1
        report["writtenRecords"] += len(records)
        _persist_report(path, report)


def _verify_written_plan(
    session: Any,
    plan: Any,
    report: dict[str, Any],
    path: Path | None,
    *,
    start_date: date,
    end_date: date,
) -> None:
    """Read the written season back and refuse to report a curve that disagrees.

    Args:
        session: Authenticated ThingsBoard session.
        plan: Season plan that was written.
        report: Report updated in place with the mismatch count.
        path: Optional report destination.
        start_date: First day of the season.
        end_date: Last complete day of the season.

    Raises:
        RuntimeError: If the readback disagrees with the plan anywhere.
    """

    mismatches = verify_plan_readback(
        session,
        plan=plan,
        start_date=start_date,
        end_date=end_date,
    )
    report["readbackMismatches"] = len(mismatches)
    if mismatches:
        _fail(
            report,
            path,
            failure={"reason": "readback-mismatch", "examples": mismatches[:20]},
            message=f"Block GDD readback verification found {len(mismatches)} mismatches",
        )


def main() -> int:
    """Plan, optionally write, and exactly verify one Jan-1-based GDD season."""

    args = _parse_args()
    start_date = date(args.end_date.year, 1, 1)

    sources = resolve_block_gdd_sources(
        load_json_object(args.telemetry_inventory),
        load_json_object(args.mapping),
    )
    session = load_authenticated_session(args.config)
    daily_means, ksts_temperatures = collect_daily_means(
        session,
        sources=sources,
        start_date=start_date,
        end_date=args.end_date,
    )
    plan = build_block_gdd_plan(
        sources,
        days=iter_dates(start_date, args.end_date),
        daily_means=daily_means,
        ksts_temperatures=ksts_temperatures,
    )
    report = build_block_gdd_report(
        sources,
        daily_means,
        ksts_temperatures,
        plan,
        start_date=start_date,
        end_date=args.end_date,
        apply=args.apply,
    )
    _persist_report(args.report, report)

    unresolved = {
        name: list(series.unresolved_dates)
        for name, series in plan.series.items()
        if series.unresolved_dates
    }
    if unresolved:
        _fail(
            report,
            args.report,
            failure={"reason": "unresolved-source-days", "series": unresolved},
            message=(
                "Block GDD has unresolved source days; refusing to publish understated curves"
            ),
        )

    if args.apply:
        _write_plan_records(session, plan, report, args.report)
        _verify_written_plan(
            session,
            plan,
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
