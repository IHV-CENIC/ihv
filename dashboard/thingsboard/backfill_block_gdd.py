"""Materialize corrected block, slope-air, and quad-soil GDD telemetry.

Credential-free evidence construction belongs to
:mod:`dashboard.thingsboard.block_gdd_reporting`; this command owns live collection, optional
writes, exact readback verification, report persistence, and CLI orchestration.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from dashboard.thingsboard.block_gdd_plan import build_block_gdd_plan
from dashboard.thingsboard.block_gdd_reporting import build_block_gdd_report
from dashboard.thingsboard.block_gdd_sources import resolve_block_gdd_sources
from dashboard.thingsboard.block_gdd_telemetry import (
    collect_daily_means,
    verify_plan_readback,
)
from dashboard.thingsboard.gdd_daily_contract import TIMEZONE, iter_dates
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_writes import (
    write_batch_with_retries,
)
from scripts.json_helpers import load_json_object, write_json


DEFAULT_CONFIG = Path("dashboard/thingsboard-credentials.secret.yaml")
DEFAULT_MAPPING = Path("dashboard/device_block_map.json")
DEFAULT_TELEMETRY_INVENTORY = Path("dashboard/thingsboard/thingsboard_telemetry_keys.json")


def _date_argument(value: str) -> date:
    """Parse one ISO calendar date for argparse."""

    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from error


def _default_end_date() -> date:
    """Exclude the incomplete current vineyard day."""

    return datetime.now(TIMEZONE).date() - timedelta(days=1)


def _persist_report(path: Path | None, report: dict[str, Any]) -> None:
    """Write an optional report after each meaningful execution stage."""

    if path is not None:
        write_json(path, report, create_parents=True)


def main() -> int:
    """Plan, optionally write, and exactly verify one Jan-1-based GDD season."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument(
        "--telemetry-inventory",
        type=Path,
        default=DEFAULT_TELEMETRY_INVENTORY,
    )
    parser.add_argument("--end-date", type=_date_argument, default=_default_end_date())
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    start_date = date(args.end_date.year, 1, 1)
    if args.end_date >= datetime.now(TIMEZONE).date():
        parser.error("--end-date must be a complete day before today")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")

    mapping = load_json_object(args.mapping)
    telemetry_inventory = load_json_object(args.telemetry_inventory)
    sources = resolve_block_gdd_sources(telemetry_inventory, mapping)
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
        report["failure"] = {
            "reason": "unresolved-source-days",
            "series": unresolved,
        }
        _persist_report(args.report, report)
        raise RuntimeError(
            "Block GDD has unresolved source days; refusing to publish understated curves"
        )

    if args.apply:
        for device_id, records in plan.records_by_device.items():
            retries, failure = write_batch_with_retries(
                session,
                path=f"/api/plugins/telemetry/DEVICE/{device_id}/timeseries/ANY",
                batch=records,
                max_attempts=3,
                retry_delay_seconds=1.0,
            )
            if failure is not None:
                report["failure"] = {
                    "reason": "telemetry-write-failed",
                    "deviceId": device_id,
                    "retries": retries,
                    "error": failure,
                }
                _persist_report(args.report, report)
                raise RuntimeError(f"Block GDD write failed for {device_id}: {failure}")
            report["writtenDevices"] += 1
            report["writtenRecords"] += len(records)
            _persist_report(args.report, report)

        mismatches = verify_plan_readback(
            session,
            plan=plan,
            start_date=start_date,
            end_date=args.end_date,
        )
        report["readbackMismatches"] = len(mismatches)
        if mismatches:
            report["failure"] = {
                "reason": "readback-mismatch",
                "examples": mismatches[:20],
            }
            _persist_report(args.report, report)
            raise RuntimeError(
                f"Block GDD readback verification found {len(mismatches)} mismatches"
            )
    report["complete"] = True
    _persist_report(args.report, report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
