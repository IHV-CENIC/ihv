"""Restore explicitly selected ThingsBoard scalar fields to matched PostgreSQL packets."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sensors.reconciliation.sensor_store_frame_identity import (
    match_frame_identities,
)
from sensors.reconciliation.sensor_store_frame_reads import read_thingsboard_frames
from sensors.reconciliation import thingsboard_payload_repair_plan as repair_plan
from sensors.reconciliation import thingsboard_payload_repair_reads as repair_reads
from sensors.reconciliation import thingsboard_payload_repair_writes as repair_writes
from sensors.reconciliation.sensor_store_sources import ThingsBoardSourceIndex
from sensors.thingsboard.ts_kv import frame_counter_key_id
from common.values.time_helpers import rfc3339_timestamp_ms, utc_now_iso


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
        postgres_rows = repair_reads.read_postgres_payload_rows(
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
        thingsboard_values = repair_reads.read_thingsboard_scalar_values(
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

    report["written_value_count"] = repair_writes.apply_postgres_payload_repairs(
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
