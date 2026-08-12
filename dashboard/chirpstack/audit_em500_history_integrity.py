#!/usr/bin/env python3
"""Audit retained ThingsBoard history integrity for all EM500-CO2 devices."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

from dashboard.chirpstack.milesight_reliability_policy import TARGETS
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    load_device_snapshot,
)
from dashboard.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_timeseries_rows,
    inclusive_time_ranges,
)
from scripts.json_helpers import write_json


CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
MEASUREMENT_KEYS = (
    "data_co2",
    "data_pressure",
    "data_temperature",
    "data_humidity",
)
SETTING_KEYS = ("data_history_enable", "data_retransmit_enable")
MAX_WINDOW_MS = 7 * 24 * 60 * 60 * 1000
QUERY_LIMIT = 10_000


def _iso_from_ms(value: int | None) -> str | None:
    """Return one millisecond timestamp in UTC ISO-8601 form."""

    if value is None:
        return None
    return (
        datetime.fromtimestamp(value / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def _fetch_complete_history(
    *,
    session: Any,
    current_device_id: str,
    start_ts: int,
    end_ts: int,
) -> dict[str, list[dict[str, Any]]]:
    """Read measurement history in safe windows without truncation."""

    combined = {key: [] for key in MEASUREMENT_KEYS}
    for window_start, window_end in inclusive_time_ranges(start_ts, end_ts, MAX_WINDOW_MS):
        rows = fetch_timeseries_rows(
            session,
            device_id=current_device_id,
            keys=MEASUREMENT_KEYS,
            start_ts=window_start,
            end_ts=window_end,
            limit=QUERY_LIMIT,
        )
        for key in MEASUREMENT_KEYS:
            values = rows.get(key, [])
            if len(values) == QUERY_LIMIT:
                raise ValueError(f"EM500 history query reached its safety limit for {key}")
            combined[key].extend(values)
    return combined


def analyze_measurement_history(
    rows: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Verify that every retained observation has all four measurement values."""

    timestamps = {
        key: {int(row["ts"]) for row in rows.get(key, []) if isinstance(row.get("ts"), int)}
        for key in MEASUREMENT_KEYS
    }
    union = set().union(*timestamps.values())
    intersection = set.intersection(*timestamps.values()) if timestamps else set()
    missing_by_key = {key: len(union - values) for key, values in timestamps.items()}
    duplicate_by_key = {
        key: len(rows.get(key, [])) - len(values) for key, values in timestamps.items()
    }
    return {
        "row_counts": {key: len(rows.get(key, [])) for key in MEASUREMENT_KEYS},
        "distinct_observation_timestamps": len(union),
        "complete_observation_timestamps": len(intersection),
        "missing_values_by_key": missing_by_key,
        "duplicate_timestamps_by_key": duplicate_by_key,
        "first_observation_at": _iso_from_ms(min(union) if union else None),
        "last_observation_at": _iso_from_ms(max(union) if union else None),
        "all_retained_observations_complete": (
            union == intersection and all(value == 0 for value in duplicate_by_key.values())
        ),
    }


def audit_history(
    *,
    thingsboard_config: Path,
    recorded_at: datetime | None = None,
) -> dict[str, Any]:
    """Audit retained measurement bundles and latest storage-setting echoes."""

    end = (recorded_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    end_ts = int(end.timestamp() * 1000)
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = {device_name(item): item for item in snapshot.device_infos}
    devices: list[dict[str, Any]] = []
    for target in CO2_TARGETS:
        info = infos.get(target.name)
        current_id = device_id(info or {})
        created_time = (info or {}).get("createdTime")
        if current_id is None or not isinstance(created_time, int):
            raise ValueError(f"ThingsBoard device metadata is incomplete: {target.name}")
        history = _fetch_complete_history(
            session=snapshot.session,
            current_device_id=current_id,
            start_ts=created_time,
            end_ts=end_ts,
        )
        settings = fetch_timeseries_rows(
            snapshot.session,
            device_id=current_id,
            keys=SETTING_KEYS,
            start_ts=max(created_time, end_ts - MAX_WINDOW_MS),
            end_ts=end_ts,
            limit=100,
        )
        devices.append(
            {
                "name": target.name,
                "dev_eui": target.dev_eui,
                "thingsboard_created_at": _iso_from_ms(created_time),
                **analyze_measurement_history(history),
                "latest_setting_echoes": {
                    key: values[-1] if values else None for key, values in settings.items()
                },
            }
        )
    return {
        "schema_version": 1,
        "operation": "em500-co2-history-integrity-audit",
        "recorded_at": end.isoformat().replace("+00:00", "Z"),
        "scope": "retained ThingsBoard measurement rows",
        "target_count": len(devices),
        "complete_targets": sum(
            item["all_retained_observations_complete"] for item in devices
        ),
        "devices": devices,
    }


def main() -> int:
    """Run the read-only retained-history audit and write its report."""

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = audit_history(thingsboard_config=args.thingsboard_config)
    except (OSError, ValueError) as error:
        print(f"EM500 history integrity audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.output, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["complete_targets"] == report["target_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["MEASUREMENT_KEYS", "analyze_measurement_history", "audit_history"]
