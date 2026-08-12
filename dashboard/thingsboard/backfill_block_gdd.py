"""Materialize corrected block, slope-air, and quad-soil GDD telemetry."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from dashboard.thingsboard.block_gdd import (
    CO2_KSTS_OFFSET_C,
    CorrectedGddSeries,
    KSTS_CO2_CORRECTED_SOURCE,
    SOIL_KSTS_OFFSET_C,
)
from dashboard.thingsboard.block_gdd_plan import build_block_gdd_plan
from dashboard.thingsboard.block_gdd_sources import (
    BlockGddSources,
    resolve_block_gdd_sources,
)
from dashboard.thingsboard.block_gdd_telemetry import (
    collect_daily_means,
    verify_plan_readback,
)
from dashboard.thingsboard.hybrid_gdd_backfill import TIMEZONE, iter_dates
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


def _series_report(series: CorrectedGddSeries) -> dict[str, Any]:
    """Convert one corrected series into durable summary evidence."""

    points = series.points
    sources = Counter(point.source for point in points)
    return {
        "records": len(points),
        "sourceCounts": dict(sorted(sources.items())),
        "correctedDates": list(series.corrected_dates),
        "unresolvedDates": list(series.unresolved_dates),
        "latestCumulativeGdd": points[-1].cumulative_gdd_f if points else None,
    }


def _persist_report(path: Path | None, report: dict[str, Any]) -> None:
    """Write an optional report after each meaningful execution stage."""

    if path is not None:
        write_json(path, report, create_parents=True)


def build_co2_coverage_report(
    sources: Sequence[BlockGddSources],
    daily_means: Mapping[str, Mapping[str, Mapping[date, float]]],
    *,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Describe each CO2 sensor's native start and KSTS-baseline interval explicitly."""

    report_days = tuple(iter_dates(start_date, end_date))
    coverage: list[dict[str, Any]] = []
    for block in sources:
        for slope, device in (
            ("upslope", block.upslope),
            ("downslope", block.downslope),
        ):
            native_dates = set(daily_means.get(device.device_id, {}).get(device.keys[0], {}))
            native_start = min(native_dates) if native_dates else None
            native_end = max(native_dates) if native_dates else None
            baseline_dates = tuple(
                day for day in report_days if native_start is None or day < native_start
            )
            post_start_gap_dates = tuple(
                day
                for day in report_days
                if native_start is not None and day >= native_start and day not in native_dates
            )
            coverage.append(
                {
                    "block": block.block,
                    "slope": slope,
                    "device": device.device_name,
                    "deviceId": device.device_id,
                    "nativeDataStartDate": (
                        native_start.isoformat() if native_start else None
                    ),
                    "nativeDataEndDate": native_end.isoformat() if native_end else None,
                    "nativeDays": len(native_dates),
                    "preStartBaselineStartDate": (
                        baseline_dates[0].isoformat() if baseline_dates else None
                    ),
                    "preStartBaselineEndDate": (
                        baseline_dates[-1].isoformat() if baseline_dates else None
                    ),
                    "preStartBaselineDays": len(baseline_dates),
                    "postStartGapFallbackDays": len(post_start_gap_dates),
                    "fallbackSource": KSTS_CO2_CORRECTED_SOURCE,
                    "fallbackOffsetC": CO2_KSTS_OFFSET_C,
                }
            )
    return coverage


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
    report_days = (args.end_date - start_date).days + 1
    report: dict[str, Any] = {
        "startDate": start_date.isoformat(),
        "endDate": args.end_date.isoformat(),
        "daysConsidered": report_days,
        "baseTemperatureC": 10.0,
        "co2KstsOffsetC": CO2_KSTS_OFFSET_C,
        "soilKstsOffsetC": SOIL_KSTS_OFFSET_C,
        "blocks": [
            {
                "block": block.block,
                "upslopeDevice": block.upslope.device_name,
                "upslopeDeviceId": block.upslope.device_id,
                "downslopeDevice": block.downslope.device_name,
                "downslopeDeviceId": block.downslope.device_id,
                "upslopeSoilDevice": block.upslope_soil.device_name,
                "upslopeSoilDeviceId": block.upslope_soil.device_id,
                "downslopeSoilDevice": block.downslope_soil.device_name,
                "downslopeSoilDeviceId": block.downslope_soil.device_id,
            }
            for block in sources
        ],
        "kstsDays": len(ksts_temperatures),
        "co2SourceCoverage": build_co2_coverage_report(
            sources,
            daily_means,
            start_date=start_date,
            end_date=args.end_date,
        ),
        "series": {
            name: _series_report(series) for name, series in sorted(plan.series.items())
        },
        "apply": args.apply,
        "writtenDevices": 0,
        "writtenRecords": 0,
        "readbackMismatches": None,
        "complete": False,
    }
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
