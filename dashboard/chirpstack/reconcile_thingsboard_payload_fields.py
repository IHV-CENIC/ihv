"""Restore explicitly selected ThingsBoard scalar fields to matched PostgreSQL packets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from typing import Any

from psycopg2.extras import execute_values

from dashboard.chirpstack.payload_scalars import (
    ScalarValue,
    is_scalar_value,
)
from dashboard.chirpstack.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from dashboard.chirpstack.sensor_store_frame_reads import read_thingsboard_frames
from dashboard.chirpstack import thingsboard_payload_repair_plan as repair_plan
from dashboard.chirpstack.sensor_store_sources import (
    ThingsBoardSourceIndex,
    frame_counter_key_id,
)
from dashboard.influxdb.fleet_backfill_packets import source_value_from_columns
from map.postgres_json import json_adapter
from scripts.time_helpers import rfc3339_timestamp_ms, utc_now_iso


_WRITE_BATCH_SIZE = 2_000
_RECONCILIATION_SOURCE = "thingsboard_reconciled"


def _validated_scalar(value: object, *, key: str, timestamp_ms: int) -> ScalarValue:
    """Require one repairable scalar, naming the key and timestamp on rejection.

    A non-finite float is rejected separately, because JSON cannot carry it and the
    repair would store a value the source could never round-trip.

    Args:
        value: Value read from ThingsBoard.
        key: Telemetry key being repaired.
        timestamp_ms: Observation time in Unix milliseconds.

    Returns:
        The validated scalar.

    Raises:
        ValueError: If the value is non-finite or not a scalar.
    """

    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"non-finite ThingsBoard value for {key} at {timestamp_ms}")
    if is_scalar_value(value):
        return value
    raise ValueError(f"non-scalar ThingsBoard value for {key} at {timestamp_ms}")


def _read_thingsboard_scalar_values(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    key: str,
    start_ms: int,
    end_ms: int,
) -> dict[FrameIdentity, ScalarValue]:
    """Read one typed ThingsBoard scalar keyed by its exact packet identity."""

    with connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = %s", (key,))
        row = cursor.fetchone()
        if row is None:
            raise ValueError(f"ThingsBoard has no telemetry key {key}")
        value_key = int(row[0])
        cursor.execute(
            """
            SELECT value.ts, COALESCE(counter.long_v, counter.dbl_v::bigint),
                   value.dbl_v, value.long_v, value.str_v, value.bool_v
            FROM ts_kv value
            JOIN ts_kv counter
              ON counter.entity_id = value.entity_id
             AND counter.ts = value.ts
             AND counter.key = %s
            WHERE value.entity_id = %s AND value.key = %s
              AND value.ts >= %s AND value.ts < %s
            ORDER BY value.ts
            """,
            (frame_counter_key, device_id, value_key, start_ms, end_ms),
        )
        rows = list(cursor)

    values: dict[FrameIdentity, ScalarValue] = {}
    for timestamp_ms, frame_counter, *columns in rows:
        source_value = source_value_from_columns(columns)
        if source_value is None:
            raise ValueError(f"malformed ThingsBoard value for {key} at {timestamp_ms}")
        identity = FrameIdentity(int(timestamp_ms), int(frame_counter))
        if identity in values:
            raise ValueError(f"duplicate ThingsBoard packet value for {key}: {identity}")
        values[identity] = _validated_scalar(
            source_value.value,
            key=key,
            timestamp_ms=int(timestamp_ms),
        )
    return values


def _read_postgres_payload_rows(
    connection: Any,
    *,
    dev_eui: str,
    object_key: str,
    start_ms: int,
    end_ms: int,
) -> list[repair_plan.PostgresPayloadRow]:
    """Read exact packet identities and one selected PostgreSQL payload field."""

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT deduplication_id, observed_at_ns, f_cnt,
                   object ? %s, object -> %s
            FROM chirpstack.uplinks
            WHERE dev_eui = %s AND observed_at_ns >= %s AND observed_at_ns < %s
              AND f_cnt IS NOT NULL
              AND sources @> ARRAY['influxdb']::text[]
            ORDER BY observed_at_ns
            """,
            (
                object_key,
                object_key,
                dev_eui,
                start_ms * 1_000_000,
                end_ms * 1_000_000,
            ),
        )
        return [
            repair_plan.PostgresPayloadRow(
                identity=FrameIdentity(int(observed_at_ns) // 1_000_000, int(frame_counter)),
                deduplication_id=str(deduplication_id),
                observed_at_ns=int(observed_at_ns),
                has_value=bool(has_value),
                value=value,
            )
            for deduplication_id, observed_at_ns, frame_counter, has_value, value in cursor
        ]


_REPAIR_STATEMENT = """
    WITH repairs (
        deduplication_id, observed_at_ns, frame_counter,
        object_key, field_value
    ) AS (VALUES %s)
    UPDATE chirpstack.uplinks AS uplink
    SET object = uplink.object || jsonb_build_object(
            repairs.object_key, repairs.field_value
        ),
        sources = (
            SELECT array_agg(DISTINCT source ORDER BY source)
            FROM unnest(
                uplink.sources || ARRAY['thingsboard_reconciled']::text[]
            ) AS source
        ),
        updated_at = now()
    FROM repairs
    WHERE uplink.deduplication_id = repairs.deduplication_id
      AND uplink.observed_at_ns = repairs.observed_at_ns
      AND uplink.f_cnt = repairs.frame_counter
      AND NOT (uplink.object ? repairs.object_key)
    RETURNING uplink.deduplication_id
    """

_REPAIR_TEMPLATE = "(%s::uuid, %s::bigint, %s::bigint, %s::text, %s::jsonb)"


def _apply_postgres_payload_repairs(
    connection: Any,
    candidates: Sequence[repair_plan.PostgresPayloadRepairCandidate],
) -> int:
    """Atomically add every approved field while refusing existing-key overwrites.

    The whole run shares one transaction, so a failure part way through leaves no
    partially repaired rows behind.

    Args:
        connection: Sensor-store database connection.
        candidates: Approved field additions.

    Returns:
        The number of rows the repair changed.

    Raises:
        ValueError: If a batch changed fewer rows than it carried.
    """

    written = 0
    with connection:
        with connection.cursor() as cursor:
            for offset in range(0, len(candidates), _WRITE_BATCH_SIZE):
                batch = candidates[offset : offset + _WRITE_BATCH_SIZE]
                written += _apply_repair_batch(cursor, batch)
    return written


def _apply_repair_batch(
    cursor: Any,
    batch: Sequence[repair_plan.PostgresPayloadRepairCandidate],
) -> int:
    """Apply one batch and require every candidate in it to land.

    The statement skips a row whose object already carries the key, so it can never
    overwrite a decoded value. A short result therefore means the source moved since
    the plan was made, and the run stops rather than reporting a partial repair.

    Args:
        cursor: Open cursor inside the caller's transaction.
        batch: Approved field additions for this batch.

    Returns:
        The number of rows this batch changed.

    Raises:
        ValueError: If fewer rows changed than the batch carried.
    """

    rows = [
        (
            item.deduplication_id,
            item.observed_at_ns,
            item.frame_counter,
            item.object_key,
            json_adapter(item.value),
        )
        for item in batch
    ]
    updated = execute_values(
        cursor,
        _REPAIR_STATEMENT,
        rows,
        template=_REPAIR_TEMPLATE,
        page_size=_WRITE_BATCH_SIZE,
        fetch=True,
    )
    if len(updated) != len(batch):
        raise ValueError(
            "PostgreSQL payload repair changed concurrently: "
            f"expected {len(batch)} updates, wrote {len(updated)}"
        )
    return len(updated)


def _plan_selected_repairs(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    device_names: set[str],
    payload_keys: set[str],
) -> tuple[list[repair_plan.PostgresPayloadRepairCandidate], list[dict[str, Any]]]:
    """Plan the approved field additions for every selected device and key.

    Args:
        parity_report: Completed packet-parity report naming the window and devices.
        thingsboard_connection: ThingsBoard database connection.
        postgres_connection: Sensor-store database connection.
        device_names: Device names the operator selected.
        payload_keys: Payload keys the operator selected.

    Returns:
        The approved repair candidates and the per-device planning evidence.

    Raises:
        ValueError: If a device has no ThingsBoard source, or a source value is not a
            repairable scalar.
    """

    start_ms = rfc3339_timestamp_ms(str(parity_report["window_start"]))
    end_ms = rfc3339_timestamp_ms(str(parity_report["window_end"]))
    sources = ThingsBoardSourceIndex.from_connection(thingsboard_connection)
    frame_counter_key = frame_counter_key_id(thingsboard_connection)

    candidates: list[repair_plan.PostgresPayloadRepairCandidate] = []
    results: list[dict[str, Any]] = []
    for device_report, key in repair_plan.selected_device_reports(
        parity_report,
        device_names=device_names,
        payload_keys=payload_keys,
    ):
        device_name = str(device_report["device_name"])
        dev_eui = str(device_report["dev_eui"]).lower()
        source = sources.match(dev_eui=dev_eui, device_name=device_name)
        object_key = key.removeprefix("data_")
        thingsboard_frames = read_thingsboard_frames(
            thingsboard_connection,
            device_id=str(source["id"]),
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_rows = _read_postgres_payload_rows(
            postgres_connection,
            dev_eui=dev_eui,
            object_key=object_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_frames = [item.identity for item in postgres_rows]
        matches, thingsboard_only, postgres_only = match_frame_identities(
            thingsboard_frames,
            postgres_frames,
        )
        if thingsboard_only or postgres_only:
            raise ValueError(
                f"current packet parity drifted for {device_name}: "
                f"thingsboard_only={len(thingsboard_only)}, "
                f"postgres_only={len(postgres_only)}"
            )
        thingsboard_values = _read_thingsboard_scalar_values(
            thingsboard_connection,
            device_id=str(source["id"]),
            frame_counter_key=frame_counter_key,
            key=key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        current_candidates, result = repair_plan.plan_postgres_payload_repairs(
            matches,
            device_name=device_name,
            dev_eui=dev_eui,
            object_key=object_key,
            thingsboard_values=thingsboard_values,
            postgres_rows=postgres_rows,
        )
        candidates.extend(current_candidates)
        results.append(
            {
                "device_name": device_name,
                "dev_eui": dev_eui,
                "key": key,
                **result,
            }
        )
    return candidates, results


def reconcile_thingsboard_payload_fields(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    device_names: set[str] | None,
    payload_keys: set[str] | None,
    apply: bool,
    approved_plan_sha256: str | None = None,
    approved_value_count: int | None = None,
) -> dict[str, Any]:
    """Plan or atomically apply explicit ThingsBoard scalar additions to PostgreSQL."""

    if not parity_report.get("all_counter_bearing_frames_match"):
        raise ValueError("packet parity must be complete before field repair")
    if not device_names:
        raise ValueError("RECONCILIATION_DEVICES must explicitly select repair devices")
    if not payload_keys:
        raise ValueError("RECONCILIATION_PAYLOAD_KEYS must explicitly select repair keys")
    if any(not key.startswith("data_") for key in payload_keys):
        raise ValueError("selected payload keys must use canonical data_ names")

    candidates, device_reports = _plan_selected_repairs(
        parity_report=parity_report,
        thingsboard_connection=thingsboard_connection,
        postgres_connection=postgres_connection,
        device_names=device_names,
        payload_keys=payload_keys,
    )
    conflict_count = sum(item["conflicting_value_count"] for item in device_reports)
    plan_sha256 = repair_plan.payload_repair_plan_sha256(candidates)
    report: dict[str, Any] = {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "window_start": parity_report["window_start"],
        "window_end": parity_report["window_end"],
        "scope": "explicit ThingsBoard scalar additions to exact matched PostgreSQL packets",
        "apply": apply,
        "selected_devices": sorted(device_names),
        "selected_payload_keys": sorted(payload_keys),
        "planned_value_count": len(candidates),
        "conflicting_value_count": conflict_count,
        "plan_sha256": plan_sha256,
        "eligible_for_apply": bool(candidates) and conflict_count == 0,
        "written_value_count": 0,
        "remaining_candidate_value_count": len(candidates),
        "post_write_conflicting_value_count": conflict_count,
        "candidate_samples": repair_plan.payload_repair_candidate_samples(candidates),
        "devices": device_reports,
        "credentials_in_report": False,
        "raw_values_in_report": False,
    }
    if not apply:
        return report
    if conflict_count:
        raise ValueError(f"selected repair has {conflict_count} current value conflicts")
    if approved_plan_sha256 != plan_sha256:
        raise ValueError("RECONCILIATION_APPROVED_PLAN_SHA256 does not match the live plan")
    if approved_value_count != len(candidates):
        raise ValueError(
            "RECONCILIATION_APPROVED_VALUE_COUNT does not match the live plan: "
            f"approved={approved_value_count}, current={len(candidates)}"
        )

    report["written_value_count"] = _apply_postgres_payload_repairs(
        postgres_connection,
        candidates,
    )
    remaining, post_write_reports = _plan_selected_repairs(
        parity_report=parity_report,
        thingsboard_connection=thingsboard_connection,
        postgres_connection=postgres_connection,
        device_names=device_names,
        payload_keys=payload_keys,
    )
    post_write_conflicts = sum(item["conflicting_value_count"] for item in post_write_reports)
    report["remaining_candidate_value_count"] = len(remaining)
    report["post_write_conflicting_value_count"] = post_write_conflicts
    report["post_write_devices"] = post_write_reports
    report["post_write_verified"] = not remaining and post_write_conflicts == 0
    if not report["post_write_verified"]:
        raise ValueError(
            "PostgreSQL payload repair did not converge: "
            f"remaining={len(remaining)}, conflicts={post_write_conflicts}"
        )
    return report


__all__ = [
    "reconcile_thingsboard_payload_fields",
]
