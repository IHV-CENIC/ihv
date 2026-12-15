"""Plan explicit, no-overwrite ThingsBoard scalar repairs for PostgreSQL."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
from typing import Any

from sensors.reconciliation.payload_scalars import ScalarValue, scalar_values_equal
from sensors.reconciliation.sensor_store.frame_identity import FrameIdentity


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
    """Plan missing PostgreSQL scalar additions on already matched packets.

    Require complete packet-pair coverage and report counts for unmatched identities.
    Candidate and conflict-sample order follows the supplied matches.
    """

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
        elif scalar_values_equal(thingsboard_value, postgres_row.value):
            equal_value_count += 1
        else:
            conflict_frames.append(
                {
                    "thingsboard_timestamp_ms": thingsboard_frame.timestamp_ms,
                    "postgres_timestamp_ms": postgres_frame.timestamp_ms,
                    "frame_counter": thingsboard_frame.frame_counter,
                }
            )

    unmatched_thingsboard_values = set(thingsboard_values) - matched_thingsboard
    unmatched_postgres_rows = set(postgres_by_identity) - matched_postgres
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


def selected_device_reports(
    parity_report: Mapping[str, Any],
    *,
    device_names: set[str],
    payload_keys: set[str],
) -> list[tuple[Mapping[str, Any], str]]:
    """Return explicit device/key report pairs after validating complete selection."""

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


def payload_repair_plan_sha256(
    candidates: Sequence[PostgresPayloadRepairCandidate],
) -> str:
    """Return the stable digest binding an approved repair to typed candidate values."""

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


def payload_repair_candidate_samples(
    candidates: Sequence[PostgresPayloadRepairCandidate],
) -> list[dict[str, object]]:
    """Return bounded identity-only samples without raw repair values."""

    return [
        {
            "device_name": item.device_name,
            "thingsboard_timestamp_ms": item.thingsboard_timestamp_ms,
            "postgres_timestamp_ms": item.postgres_timestamp_ms,
            "frame_counter": item.frame_counter,
            "key": f"data_{item.object_key}",
        }
        for item in candidates[:5]
    ]


__all__ = [
    "PostgresPayloadRepairCandidate",
    "PostgresPayloadRow",
    "payload_repair_candidate_samples",
    "payload_repair_plan_sha256",
    "plan_postgres_payload_repairs",
    "selected_device_reports",
]
