#!/usr/bin/env python3
"""Restore decoded fields retained in Postgres/Influx but absent from ThingsBoard."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dashboard.chirpstack import postgres_payload_repair_plan as repair_plan
from dashboard.chirpstack.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from dashboard.chirpstack.sensor_store_parity import read_thingsboard_frames
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from scripts.time_helpers import rfc3339_timestamp_ms, utc_now_iso


def _read_scalar_postgres_rows(
    connection: Any,
    *,
    dev_eui: str,
    object_key: str,
    start_ms: int,
    end_ms: int,
) -> list[tuple[int, int, Mapping[str, Any]]]:
    """Read only frames whose decoded object retains a repairable scalar key."""

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT observed_at_ns / 1000000, f_cnt, object -> %s
            FROM chirpstack.uplinks
            WHERE dev_eui = %s AND observed_at_ns >= %s AND observed_at_ns < %s
              AND f_cnt IS NOT NULL
              AND sources @> ARRAY['influxdb']::text[]
              AND jsonb_typeof(object -> %s) IN ('boolean', 'number', 'string')
            ORDER BY observed_at_ns
            """,
            (
                object_key,
                dev_eui,
                start_ms * 1_000_000,
                end_ms * 1_000_000,
                object_key,
            ),
        )
        return [
            (int(timestamp_ms), int(frame_counter), {object_key: scalar_value})
            for timestamp_ms, frame_counter, scalar_value in cursor
        ]


@dataclass(frozen=True)
class _ThingsBoardSources:
    """Index the ThingsBoard devices and the key a repair plan reads.

    Attributes:
        by_eui: Device records keyed by lowercase DevEUI.
        by_name: Device records keyed by device name.
        frame_counter_key: Telemetry key ID of ``f_cnt``.
    """

    by_eui: Mapping[str, Mapping[str, Any]]
    by_name: Mapping[str, Mapping[str, Any]]
    frame_counter_key: int

    def match(self, *, dev_eui: str, device_name: str) -> Mapping[str, Any]:
        """Find one parity device's ThingsBoard record.

        DevEUI is tried first, because a device can be renamed without changing it.

        Args:
            dev_eui: Lowercase DevEUI from the parity report.
            device_name: Device name from the parity report.

        Returns:
            The matched ThingsBoard device record.

        Raises:
            ValueError: If neither the DevEUI nor the name matches a device.
        """

        source = self.by_eui.get(dev_eui) or self.by_name.get(device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")
        return source


@dataclass(frozen=True)
class _DevicePlan:
    """One device's planned repair records and the keys behind them.

    Attributes:
        records: Timestamped value records, ordered by timestamp.
        repairable_keys: Keys with at least one repairable Postgres scalar.
        skipped_non_scalar_keys: Keys Postgres retained without a usable scalar.
    """

    records: list[dict[str, Any]]
    repairable_keys: list[str]
    skipped_non_scalar_keys: list[str]


def reconcile_postgres_payload_fields(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    thingsboard_config: Path,
    apply: bool,
) -> dict[str, Any]:
    """Plan or write Postgres-authoritative scalar fields missing in ThingsBoard.

    Args:
        parity_report: Completed packet-parity report naming the window and devices.
        thingsboard_connection: ThingsBoard database connection.
        postgres_connection: Sensor-store database connection.
        thingsboard_config: Credential file used only when applying.
        apply: Whether to write the plan through the ThingsBoard API.

    Returns:
        The planned and, when applying, written record and value counts.

    Raises:
        ValueError: If parity is incomplete, the report is malformed, a device has no
            ThingsBoard source, or an existing ThingsBoard value conflicts.
    """

    if not parity_report.get("all_counter_bearing_frames_match"):
        raise ValueError("packet parity must be complete before field repair")
    start_ms = rfc3339_timestamp_ms(str(parity_report["window_start"]))
    end_ms = rfc3339_timestamp_ms(str(parity_report["window_end"]))
    sources = _thingsboard_sources(thingsboard_connection)

    device_reports: list[dict[str, Any]] = []
    writes: dict[str, list[dict[str, Any]]] = {}
    for device_report in _parity_devices(parity_report):
        keys = repair_plan.postgres_authoritative_keys(device_report)
        if not keys:
            continue
        device_name = str(device_report["device_name"])
        dev_eui = str(device_report["dev_eui"]).lower()
        source = sources.match(dev_eui=dev_eui, device_name=device_name)
        plan = _plan_device(
            keys,
            device_name=device_name,
            dev_eui=dev_eui,
            source=source,
            sources=sources,
            thingsboard_connection=thingsboard_connection,
            postgres_connection=postgres_connection,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        writes[str(source["id"])] = plan.records
        device_reports.append(
            {
                "device_name": device_name,
                "dev_eui": dev_eui,
                "keys": plan.repairable_keys,
                "skipped_non_scalar_keys": plan.skipped_non_scalar_keys,
                "planned_record_count": len(plan.records),
                "planned_value_count": sum(len(record["values"]) for record in plan.records),
            }
        )

    report = _plan_report(device_reports, apply=apply)
    if not apply:
        return report
    _write_planned_records(report, writes, thingsboard_config=thingsboard_config)
    return report


def _thingsboard_sources(connection: Any) -> _ThingsBoardSources:
    """Read the device inventory and the frame-counter key once per run.

    Args:
        connection: ThingsBoard database connection.

    Returns:
        The DevEUI and name indexes plus the ``f_cnt`` telemetry key ID.

    Raises:
        ValueError: If ThingsBoard has no ``f_cnt`` telemetry key.
    """

    devices = read_thingsboard_devices(connection)
    with connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
        row = cursor.fetchone()
    if row is None:
        raise ValueError("ThingsBoard has no f_cnt telemetry key")
    return _ThingsBoardSources(
        by_eui={str(item["dev_eui"]).lower(): item for item in devices if item.get("dev_eui")},
        by_name={str(item["name"]): item for item in devices},
        frame_counter_key=int(row[0]),
    )


def _parity_devices(parity_report: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    """Yield the parity report's device entries, checking each as it is reached.

    Entries are checked one at a time rather than up front, so a device that fails
    earlier in the report is still reported before a malformed entry later in it.

    Args:
        parity_report: Completed packet-parity report.

    Yields:
        Each device entry, in report order.

    Raises:
        ValueError: If the device list is absent or an entry is not an object.
    """

    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    for device_report in devices:
        if not isinstance(device_report, Mapping):
            raise ValueError("parity device entry must be an object")
        yield device_report


def _plan_device(
    keys: Sequence[str],
    *,
    device_name: str,
    dev_eui: str,
    source: Mapping[str, Any],
    sources: _ThingsBoardSources,
    thingsboard_connection: Any,
    postgres_connection: Any,
    start_ms: int,
    end_ms: int,
) -> _DevicePlan:
    """Plan every repairable key for one device and merge them by timestamp.

    Two keys repaired at the same sink timestamp become one telemetry record, so the
    write sends one request per timestamp rather than one per key.

    Args:
        keys: Postgres-authoritative keys for this device.
        device_name: Device name used in diagnostics.
        dev_eui: Lowercase DevEUI used for the Postgres read.
        source: Matched ThingsBoard device record.
        sources: Shared device indexes and frame-counter key.
        thingsboard_connection: ThingsBoard database connection.
        postgres_connection: Sensor-store database connection.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Exclusive window end in Unix milliseconds.

    Returns:
        The merged records and the repaired and skipped key lists.

    Raises:
        ValueError: If an existing ThingsBoard value conflicts with the plan.
    """

    key_ids = _telemetry_key_ids(thingsboard_connection, keys)
    records_by_timestamp: dict[int, dict[str, Any]] = defaultdict(dict)
    repairable_keys: list[str] = []
    skipped_non_scalar_keys: list[str] = []
    for key in keys:
        postgres_rows = _read_scalar_postgres_rows(
            postgres_connection,
            dev_eui=dev_eui,
            object_key=key.removeprefix("data_"),
            start_ms=start_ms,
            end_ms=end_ms,
        )
        if not postgres_rows:
            skipped_non_scalar_keys.append(key)
            continue
        repairable_keys.append(key)
        for record in _key_records(
            key,
            device_name=device_name,
            postgres_rows=postgres_rows,
            source=source,
            sources=sources,
            thingsboard_connection=thingsboard_connection,
            missing_value_key=key_ids.get(key),
            start_ms=start_ms,
            end_ms=end_ms,
        ):
            records_by_timestamp[int(record["ts"])].update(record["values"])
    return _DevicePlan(
        records=[
            {"ts": timestamp_ms, "values": records_by_timestamp[timestamp_ms]}
            for timestamp_ms in sorted(records_by_timestamp)
        ],
        repairable_keys=repairable_keys,
        skipped_non_scalar_keys=skipped_non_scalar_keys,
    )


def _key_records(
    key: str,
    *,
    device_name: str,
    postgres_rows: Sequence[tuple[int, int, Mapping[str, Any]]],
    source: Mapping[str, Any],
    sources: _ThingsBoardSources,
    thingsboard_connection: Any,
    missing_value_key: int | None,
    start_ms: int,
    end_ms: int,
) -> list[dict[str, Any]]:
    """Plan one key's repair records against the matched packet pairs.

    Args:
        key: Canonical telemetry key being repaired.
        device_name: Device name used in the conflict message.
        postgres_rows: Retained Postgres scalars for the key, ordered by time.
        source: Matched ThingsBoard device record.
        sources: Shared device indexes and frame-counter key.
        thingsboard_connection: ThingsBoard database connection.
        missing_value_key: Telemetry key ID, or None when ThingsBoard lacks the key.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Exclusive window end in Unix milliseconds.

    Returns:
        Timestamped value records planned for this key.

    Raises:
        ValueError: If an existing ThingsBoard value conflicts with the plan.
    """

    thingsboard_frames = read_thingsboard_frames(
        thingsboard_connection,
        device_id=source["id"],
        frame_counter_key=sources.frame_counter_key,
        start_ms=start_ms,
        end_ms=end_ms,
        missing_value_key=missing_value_key,
    )
    postgres_frames = [
        FrameIdentity(timestamp_ms, frame_counter)
        for timestamp_ms, frame_counter, _object_payload in postgres_rows
    ]
    postgres_objects = {
        timestamp_ms: object_payload
        for timestamp_ms, _frame_counter, object_payload in postgres_rows
    }
    matches, _missing_postgres, _missing_thingsboard = match_frame_identities(
        thingsboard_frames,
        postgres_frames,
    )
    key_records, conflicts = repair_plan.missing_thingsboard_values(
        matches,
        postgres_objects=postgres_objects,
        thingsboard_values={},
        keys=[key],
    )
    if conflicts:
        raise ValueError(
            f"existing ThingsBoard payload conflicts for {device_name}: {conflicts[:3]}"
        )
    return key_records


def _telemetry_key_ids(connection: Any, keys: Sequence[str]) -> dict[str, int]:
    """Read the telemetry key IDs for the keys this device repairs."""

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT key_id, key FROM key_dictionary WHERE key = ANY(%s)",
            (keys,),
        )
        return {str(key): int(key_id) for key_id, key in cursor}


def _plan_report(
    device_reports: Sequence[Mapping[str, Any]], *, apply: bool
) -> dict[str, Any]:
    """Build the credential-free plan report before any write runs."""

    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": apply,
        "planned_device_count": len(device_reports),
        "planned_record_count": sum(item["planned_record_count"] for item in device_reports),
        "planned_value_count": sum(item["planned_value_count"] for item in device_reports),
        "written_record_count": 0,
        "written_value_count": 0,
        "write_retry_count": 0,
        "write_failure": None,
        "devices": list(device_reports),
        "credentials_in_report": False,
    }


def _write_planned_records(
    report: dict[str, Any],
    writes: Mapping[str, list[dict[str, Any]]],
    *,
    thingsboard_config: Path,
) -> None:
    """Write every planned batch, stopping at the first batch that keeps failing.

    The report is updated as batches land, so a stopped run still records exactly
    what was written before the failure.

    Args:
        report: Plan report, updated in place with write counts and any failure.
        writes: Planned records keyed by ThingsBoard device ID.
        thingsboard_config: Credential file for the authenticated session.
    """

    session = load_authenticated_session(thingsboard_config)
    for device_id, records in writes.items():
        for batch in iter_telemetry_batches(records, batch_size=500):
            retries, failure = write_batch_with_retries(
                session,
                path=f"/api/plugins/telemetry/DEVICE/{device_id}/timeseries/ANY",
                batch=batch,
                max_attempts=3,
                retry_delay_seconds=1,
            )
            report["write_retry_count"] += retries
            if failure is not None:
                report["write_failure"] = failure
                return
            report["written_record_count"] += len(batch)
            report["written_value_count"] += sum(len(record["values"]) for record in batch)


__all__ = ["reconcile_postgres_payload_fields"]
