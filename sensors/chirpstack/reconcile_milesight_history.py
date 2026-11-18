#!/usr/bin/env python3
"""Reconcile captured Milesight history into ThingsBoard at original timestamps."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

from sensors.chirpstack.history_recovery import (
    HistoricalRecord,
    MilesightFamily,
    decode_milesight_history,
    missing_thingsboard_records,
)
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_device_queries import (
    DeviceSnapshot,
    device_name,
    load_device_snapshot,
)
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession
from sensors.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_complete_timeseries_rows,
)
from sensors.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from common.io.json_helpers import load_json_object, write_json
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def records_from_probe(
    report: dict[str, Any],
    *,
    family: MilesightFamily,
) -> list[HistoricalRecord]:
    """Decode only raw ``20ce`` uplinks from a capture report."""

    uplinks = report.get("uplinks")
    if not isinstance(uplinks, list):
        raise ValueError("Probe report is missing its uplinks list")
    records: list[HistoricalRecord] = []
    for item in uplinks:
        if not isinstance(item, dict):
            continue
        value = item.get("data")
        if not isinstance(value, str):
            continue
        raw = bytes.fromhex(value)
        if raw.startswith(b"\x20\xce"):
            records.extend(decode_milesight_history(family, raw))
    return records


def _resolve_device(
    snapshot: DeviceSnapshot,
    expected_name: str,
) -> tuple[ThingsBoardSession, str]:
    """Resolve one device name to exactly one ThingsBoard entity.

    Two devices sharing a name cannot be told apart, so an ambiguous name fails rather
    than reconciling against a guess.

    Args:
        snapshot: Device inventory snapshot.
        expected_name: Exact device name to resolve.

    Returns:
        The authenticated session and the resolved entity identifier.

    Raises:
        ValueError: If the name matches no device, several devices, or one with no ID.
    """

    matches = [item for item in snapshot.device_infos if device_name(item) == expected_name]
    if len(matches) != 1:
        raise ValueError(f"Expected one ThingsBoard device named {expected_name!r}")
    current_id = entity_id_from_item(matches[0])
    if current_id is None:
        raise ValueError(f"ThingsBoard device {expected_name!r} has no ID")
    return snapshot.session, current_id


def reconcile(
    *,
    probe_report: dict[str, Any],
    family: MilesightFamily,
    device_name_value: str,
    thingsboard_config: Path,
    apply: bool,
) -> dict[str, Any]:
    """Plan or apply exact-timestamp, missing-only ThingsBoard records."""

    records = records_from_probe(probe_report, family=family)
    result: dict[str, Any] = {
        "family": family.value,
        "thingsboard_device": device_name_value,
        "source_records": len(records),
        "apply": apply,
        "planned_records": 0,
        "planned_values": 0,
        "written_records": 0,
        "written_values": 0,
        "post_apply_missing_records": None,
    }
    if not records:
        return result

    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    session, current_id = _resolve_device(snapshot, device_name_value)
    keys = sorted({key for record in records for key in record.values})
    start_ts = min(record.timestamp_ms for record in records)
    end_ts = max(record.timestamp_ms for record in records)
    existing = fetch_complete_timeseries_rows(
        session,
        device_id=current_id,
        keys=keys,
        start_ts=start_ts,
        end_ts=end_ts,
        limit=5000,
    )
    planned = missing_thingsboard_records(records, existing)
    result["planned_records"] = len(planned)
    result["planned_values"] = sum(len(item["values"]) for item in planned)
    if not apply or not planned:
        return result

    retries, failure = write_batch_with_retries(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{current_id}/timeseries/ANY",
        batch=planned,
        max_attempts=3,
        retry_delay_seconds=1,
    )
    result["write_retries"] = retries
    if failure is not None:
        result["failure"] = failure
        return result
    result["written_records"] = len(planned)
    result["written_values"] = result["planned_values"]
    verified = fetch_complete_timeseries_rows(
        session,
        device_id=current_id,
        keys=keys,
        start_ts=start_ts,
        end_ts=end_ts,
        limit=5000,
    )
    result["post_apply_missing_records"] = len(missing_thingsboard_records(records, verified))
    return result


def main() -> int:
    """Run a dry-run reconciliation unless ``--apply`` is explicit."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-report", type=Path, required=True)
    parser.add_argument(
        "--family", choices=[item.value for item in MilesightFamily], required=True
    )
    parser.add_argument("--device-name", required=True)
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    try:
        result = reconcile(
            probe_report=load_json_object(args.probe_report),
            family=MilesightFamily(args.family),
            device_name_value=args.device_name,
            thingsboard_config=args.thingsboard_config,
            apply=args.apply,
        )
    except (OSError, ValueError) as error:
        print(f"Milesight reconciliation failed: {error}", file=sys.stderr)
        return 1
    write_json(args.output, result, create_parents=True, sort_keys=True)
    print(
        f"source={result['source_records']} planned={result['planned_records']} "
        f"written={result['written_records']}"
    )
    if result.get("failure"):
        return 1
    if args.apply and result.get("post_apply_missing_records") not in {0, None}:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
