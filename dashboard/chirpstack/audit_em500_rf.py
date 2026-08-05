#!/usr/bin/env python3
"""Audit EM500-CO2 frame-counter loss around the isolated DR2 pilot."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import median
import sys
from typing import Any

from dashboard.chirpstack.milesight_reliability_features import TARGETS
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    load_device_snapshot,
)
from dashboard.thingsboard.thingsboard_telemetry_reads import fetch_timeseries_rows
from scripts.json_helpers import write_json


PILOT_STARTED_AT = datetime.fromisoformat("2026-08-04T04:19:07.843+00:00")
MINIMUM_EVALUATION_HOURS = 24
CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
RF_KEYS = ("f_cnt", "dr", "rssi", "snr")


def _iso_from_ms(value: int) -> str:
    """Return one millisecond Unix timestamp in UTC ISO-8601 form."""

    return (
        datetime.fromtimestamp(value / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def _numeric_values(rows: list[dict[str, Any]], *, integer: bool) -> list[float | int]:
    """Return numeric telemetry values while rejecting malformed rows."""

    values: list[float | int] = []
    for row in rows:
        raw = row.get("value")
        try:
            values.append(int(raw) if integer else float(raw))
        except (TypeError, ValueError) as error:
            raise ValueError(f"Malformed telemetry value: {raw!r}") from error
    return values


def analyze_frame_counters(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate counter-proven missing uplinks within one retained window."""

    ordered = sorted(rows, key=lambda item: item.get("ts", -1))
    counters = _numeric_values(ordered, integer=True)
    gaps: list[dict[str, Any]] = []
    for previous_row, previous, current_row, current in zip(
        ordered, counters, ordered[1:], counters[1:], strict=False
    ):
        delta = int(current) - int(previous)
        if delta < 1:
            raise ValueError("Frame counter did not increase monotonically")
        if delta > 1:
            gaps.append(
                {
                    "after": _iso_from_ms(int(previous_row["ts"])),
                    "before": _iso_from_ms(int(current_row["ts"])),
                    "previous_f_cnt": int(previous),
                    "current_f_cnt": int(current),
                    "missing_uplinks": delta - 1,
                }
            )
    missing = sum(item["missing_uplinks"] for item in gaps)
    counter_span = len(ordered) + missing
    return {
        "received_uplinks": len(ordered),
        "counter_span_uplinks": counter_span,
        "missing_uplinks": missing,
        "loss_rate": missing / counter_span if counter_span else None,
        "first_at": _iso_from_ms(int(ordered[0]["ts"])) if ordered else None,
        "last_at": _iso_from_ms(int(ordered[-1]["ts"])) if ordered else None,
        "first_f_cnt": int(counters[0]) if counters else None,
        "last_f_cnt": int(counters[-1]) if counters else None,
        "gaps": gaps,
    }


def _radio_summary(rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Summarize data rates and link measurements for one window."""

    dr_values = [int(value) for value in _numeric_values(rows.get("dr", []), integer=True)]
    rssi_values = _numeric_values(rows.get("rssi", []), integer=False)
    snr_values = _numeric_values(rows.get("snr", []), integer=False)
    return {
        "data_rate_counts": dict(sorted(Counter(dr_values).items())),
        "median_rssi_dbm": median(rssi_values) if rssi_values else None,
        "median_snr_db": median(snr_values) if snr_values else None,
    }


def _collect_window(
    *,
    session: Any,
    current_device_id: str,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Read and analyze one bounded ThingsBoard RF window."""

    rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=RF_KEYS,
        start_ts=int(start.timestamp() * 1000),
        end_ts=int(end.timestamp() * 1000),
        limit=10_000,
    )
    if any(len(values) == 10_000 for values in rows.values()):
        raise ValueError("EM500 RF telemetry query reached its safety limit")
    return {
        "start": start.isoformat().replace("+00:00", "Z"),
        "end": end.isoformat().replace("+00:00", "Z"),
        **analyze_frame_counters(rows.get("f_cnt", [])),
        **_radio_summary(rows),
    }


def audit_rf(
    *,
    thingsboard_config: Path,
    recorded_at: datetime | None = None,
) -> dict[str, Any]:
    """Compare matched pre/post windows and the full available pilot window."""

    end = (recorded_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    elapsed = end - PILOT_STARTED_AT
    if elapsed.total_seconds() <= 0:
        raise ValueError("The DR2 pilot has not started")
    matched_duration = min(elapsed, timedelta(hours=12))
    pre_start = PILOT_STARTED_AT - matched_duration
    pre_end = PILOT_STARTED_AT - timedelta(milliseconds=1)
    post_end = PILOT_STARTED_AT + matched_duration
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = {device_name(item): item for item in snapshot.device_infos}
    devices: list[dict[str, Any]] = []
    for target in CO2_TARGETS:
        info = infos.get(target.name)
        current_id = device_id(info or {})
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {target.name}")
        devices.append(
            {
                "name": target.name,
                "dev_eui": target.dev_eui,
                "pre_matched": _collect_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=pre_start,
                    end=pre_end,
                ),
                "post_matched": _collect_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=PILOT_STARTED_AT,
                    end=post_end,
                ),
                "post_available": _collect_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=PILOT_STARTED_AT,
                    end=end,
                ),
            }
        )
    unit_5 = next(item for item in devices if item["name"].endswith("-5"))
    pre_rate = unit_5["pre_matched"]["loss_rate"]
    post_rate = unit_5["post_matched"]["loss_rate"]
    minimum_complete = elapsed >= timedelta(hours=MINIMUM_EVALUATION_HOURS)
    improved = pre_rate is not None and post_rate is not None and post_rate < pre_rate
    return {
        "schema_version": 1,
        "operation": "em500-co2-rf-pilot-audit",
        "recorded_at": end.isoformat().replace("+00:00", "Z"),
        "pilot_started_at": PILOT_STARTED_AT.isoformat().replace("+00:00", "Z"),
        "elapsed_hours": elapsed.total_seconds() / 3600,
        "minimum_evaluation_hours": MINIMUM_EVALUATION_HOURS,
        "minimum_window_complete": minimum_complete,
        "matched_window_hours": matched_duration.total_seconds() / 3600,
        "unit_5_matched_loss_rate_improved": improved,
        "conclusion": ("improved" if minimum_complete and improved else "not-improved")
        if minimum_complete
        else "provisional",
        "devices": devices,
    }


def main() -> int:
    """Run the read-only ThingsBoard RF comparison and write its report."""

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = audit_rf(thingsboard_config=args.thingsboard_config)
    except (OSError, ValueError) as error:
        print(f"EM500 RF audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.output, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "MINIMUM_EVALUATION_HOURS",
    "PILOT_STARTED_AT",
    "analyze_frame_counters",
    "audit_rf",
]
