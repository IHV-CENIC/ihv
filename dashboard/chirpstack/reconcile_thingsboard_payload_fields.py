"""Restore explicitly selected ThingsBoard scalar fields to matched PostgreSQL packets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any

from psycopg2.extras import execute_values

from dashboard.chirpstack.sensor_store_parity import (
    FrameIdentity,
    match_frame_identities,
    read_thingsboard_frames,
)
from dashboard.influxdb.fleet_backfill_packets import source_value_from_columns
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from map.postgres_json import json_adapter
from scripts.time_helpers import rfc3339_timestamp_ms, utc_now_iso


_WRITE_BATCH_SIZE = 2_000
_RECONCILIATION_SOURCE = "thingsboard_reconciled"


ScalarValue = bool | int | float | str


@dataclass(frozen=True)
class PostgresPayloadRow:
    """Retain one exact PostgreSQL packet identity and selected payload-field state."""

    identity: FrameIdentity
    deduplication_id: str
    observed_at_ns: int
    has_value: bool
    value: object


@dataclass(frozen=True)
class PostgresPayloadRepairCandidate:
    """Describe one no-overwrite scalar addition to an existing PostgreSQL packet."""

    device_name: str
    dev_eui: str
    thingsboard_timestamp_ms: int
    postgres_timestamp_ms: int
    observed_at_ns: int
    frame_counter: int
    deduplication_id: str
    object_key: str
    value: ScalarValue


def plan_postgres_payload_repairs(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    device_name: str,
    dev_eui: str,
    object_key: str,
    thingsboard_values: Mapping[FrameIdentity, ScalarValue],
    postgres_rows: Sequence[PostgresPayloadRow],
) -> tuple[list[PostgresPayloadRepairCandidate], dict[str, Any]]:
    """Plan missing PostgreSQL scalar additions on already matched packets."""

    postgres_by_identity: dict[FrameIdentity, PostgresPayloadRow] = {}
    for row in postgres_rows:
        if row.identity in postgres_by_identity:
            raise ValueError(
                f"duplicate PostgreSQL packet identity for {device_name}: {row.identity}"
            )
        postgres_by_identity[row.identity] = row

    candidates: list[PostgresPayloadRepairCandidate] = []
    equal_value_count = 0
    conflict_frames: list[dict[str, int]] = []
    matched_thingsboard: set[FrameIdentity] = set()
    matched_postgres: set[FrameIdentity] = set()
    for thingsboard_frame, postgres_frame in matches:
        matched_thingsboard.add(thingsboard_frame)
        matched_postgres.add(postgres_frame)
        postgres_row = postgres_by_identity.get(postgres_frame)
        if postgres_row is None:
            raise ValueError(
                f"matched PostgreSQL packet row disappeared for {device_name}: "
                f"{postgres_frame}"
            )
        if thingsboard_frame not in thingsboard_values:
            continue
        thingsboard_value = thingsboard_values[thingsboard_frame]
        if not postgres_row.has_value:
            candidates.append(
                PostgresPayloadRepairCandidate(
                    device_name=device_name,
                    dev_eui=dev_eui,
                    thingsboard_timestamp_ms=thingsboard_frame.timestamp_ms,
                    postgres_timestamp_ms=postgres_frame.timestamp_ms,
                    observed_at_ns=postgres_row.observed_at_ns,
                    frame_counter=postgres_frame.frame_counter,
                    deduplication_id=postgres_row.deduplication_id,
                    object_key=object_key,
                    value=thingsboard_value,
                )
            )
        elif _same_scalar(thingsboard_value, postgres_row.value):
            equal_value_count += 1
        else:
            conflict_frames.append(
                {
                    "thingsboard_timestamp_ms": thingsboard_frame.timestamp_ms,
                    "postgres_timestamp_ms": postgres_frame.timestamp_ms,
                    "frame_counter": thingsboard_frame.frame_counter,
                }
            )

    unmatched_thingsboard_values = sorted(set(thingsboard_values) - matched_thingsboard)
    unmatched_postgres_rows = sorted(set(postgres_by_identity) - matched_postgres)
    if unmatched_thingsboard_values or unmatched_postgres_rows:
        raise ValueError(
            f"selected payload rows are outside current packet pairs for {device_name}: "
            f"thingsboard={len(unmatched_thingsboard_values)}, "
            f"postgres={len(unmatched_postgres_rows)}"
        )
    return candidates, {
        "matched_frame_count": len(matches),
        "thingsboard_value_count": len(thingsboard_values),
        "postgres_value_count": sum(row.has_value for row in postgres_rows),
        "equal_value_count": equal_value_count,
        "planned_value_count": len(candidates),
        "conflicting_value_count": len(conflict_frames),
        "conflict_frame_samples": conflict_frames[:5],
    }


def _same_scalar(left: object, right: object) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return float(left) == float(right)
    return type(left) is type(right) and left == right


def _validated_scalar(value: object, *, key: str, timestamp_ms: int) -> ScalarValue:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"non-finite ThingsBoard value for {key} at {timestamp_ms}")
        return value
    if isinstance(value, str):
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
) -> list[PostgresPayloadRow]:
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
            PostgresPayloadRow(
                identity=FrameIdentity(int(observed_at_ns) // 1_000_000, int(frame_counter)),
                deduplication_id=str(deduplication_id),
                observed_at_ns=int(observed_at_ns),
                has_value=bool(has_value),
                value=value,
            )
            for deduplication_id, observed_at_ns, frame_counter, has_value, value in cursor
        ]


def _plan_sha256(candidates: Sequence[PostgresPayloadRepairCandidate]) -> str:
    digest = hashlib.sha256()
    for candidate in sorted(
        candidates,
        key=lambda item: (
            item.dev_eui,
            item.observed_at_ns,
            item.frame_counter,
            item.object_key,
        ),
    ):
        record = {
            "deduplication_id": candidate.deduplication_id,
            "dev_eui": candidate.dev_eui,
            "frame_counter": candidate.frame_counter,
            "object_key": candidate.object_key,
            "observed_at_ns": candidate.observed_at_ns,
            "thingsboard_timestamp_ms": candidate.thingsboard_timestamp_ms,
            "value": candidate.value,
        }
        digest.update(
            json.dumps(
                record,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        )
        digest.update(b"\n")
    return digest.hexdigest()


def _apply_postgres_payload_repairs(
    connection: Any,
    candidates: Sequence[PostgresPayloadRepairCandidate],
) -> int:
    """Atomically add every approved field while refusing existing-key overwrites."""

    written = 0
    with connection:
        with connection.cursor() as cursor:
            for offset in range(0, len(candidates), _WRITE_BATCH_SIZE):
                batch = candidates[offset : offset + _WRITE_BATCH_SIZE]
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
                    """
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
                    """,
                    rows,
                    template="(%s::uuid, %s::bigint, %s::bigint, %s::text, %s::jsonb)",
                    page_size=_WRITE_BATCH_SIZE,
                    fetch=True,
                )
                updated_count = len(updated)
                if updated_count != len(batch):
                    raise ValueError(
                        "PostgreSQL payload repair changed concurrently: "
                        f"expected {len(batch)} updates, wrote {updated_count}"
                    )
                written += updated_count
    return written


def _selected_device_reports(
    parity_report: Mapping[str, Any],
    *,
    device_names: set[str],
    payload_keys: set[str],
) -> list[tuple[Mapping[str, Any], str]]:
    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    selected: list[tuple[Mapping[str, Any], str]] = []
    found_devices: set[str] = set()
    for device in devices:
        if not isinstance(device, Mapping):
            raise ValueError("parity device entry must be an object")
        device_name = str(device.get("device_name", ""))
        if device_name not in device_names:
            continue
        found_devices.add(device_name)
        mismatches = device.get("decoded_payload_mismatches")
        if not isinstance(mismatches, list):
            raise ValueError(f"payload mismatches are malformed for {device_name}")
        mismatch_keys = {
            str(item.get("key", "")) for item in mismatches if isinstance(item, Mapping)
        }
        missing_keys = sorted(payload_keys - mismatch_keys)
        if missing_keys:
            raise ValueError(
                f"parity report has no selected payload mismatches for {device_name}: "
                f"{missing_keys}"
            )
        selected.extend((device, key) for key in sorted(payload_keys))
    if found_devices != device_names:
        raise ValueError(
            f"parity report has no selected devices: {sorted(device_names - found_devices)}"
        )
    return selected


def _plan_selected_repairs(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    device_names: set[str],
    payload_keys: set[str],
) -> tuple[list[PostgresPayloadRepairCandidate], list[dict[str, Any]]]:
    start_ms = rfc3339_timestamp_ms(str(parity_report["window_start"]))
    end_ms = rfc3339_timestamp_ms(str(parity_report["window_end"]))
    thingsboard_devices = read_thingsboard_devices(thingsboard_connection)
    by_eui = {
        str(item["dev_eui"]).lower(): item
        for item in thingsboard_devices
        if item.get("dev_eui")
    }
    by_name = {str(item["name"]): item for item in thingsboard_devices}
    with thingsboard_connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
        row = cursor.fetchone()
    if row is None:
        raise ValueError("ThingsBoard has no f_cnt telemetry key")
    frame_counter_key = int(row[0])

    candidates: list[PostgresPayloadRepairCandidate] = []
    results: list[dict[str, Any]] = []
    for device_report, key in _selected_device_reports(
        parity_report,
        device_names=device_names,
        payload_keys=payload_keys,
    ):
        device_name = str(device_report["device_name"])
        dev_eui = str(device_report["dev_eui"]).lower()
        source = by_eui.get(dev_eui) or by_name.get(device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")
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
        current_candidates, result = plan_postgres_payload_repairs(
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
    plan_sha256 = _plan_sha256(candidates)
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
        "candidate_samples": [
            {
                "device_name": item.device_name,
                "thingsboard_timestamp_ms": item.thingsboard_timestamp_ms,
                "postgres_timestamp_ms": item.postgres_timestamp_ms,
                "frame_counter": item.frame_counter,
                "key": f"data_{item.object_key}",
            }
            for item in candidates[:5]
        ],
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
    "PostgresPayloadRepairCandidate",
    "PostgresPayloadRow",
    "plan_postgres_payload_repairs",
    "reconcile_thingsboard_payload_fields",
]
