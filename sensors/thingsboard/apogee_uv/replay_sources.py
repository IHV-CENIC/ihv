"""Acquire bounded ThingsBoard sources for Apogee SU-221 telemetry replay."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

from sensors.inventory.apogee_uv_contract import THINGSBOARD_DEVICE_NAME
from sensors.thingsboard.apogee_uv import records as apogee_uv_records
from sensors.thingsboard.thingsboard_device_queries import fetch_device_infos
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession

ROW_LIMIT = 5000


@dataclass(frozen=True)
class ApogeeReplayChunkPlan:
    """Record one successfully planned replay chunk before any write."""

    raw_rows: int
    invalid_raw_rows: int
    invalid_raw_samples: list[dict[str, Any]]
    already_present_records: int
    records: list[dict[str, Any]]


def resolve_device_id(session: ThingsBoardSession) -> str:
    """Resolve the exact ThingsBoard device by its stable display name.

    Args:
        session: Authenticated ThingsBoard session.

    Returns:
        Stable ThingsBoard device identifier.

    Raises:
        ValueError: If the exact device is absent, duplicated, or missing an identifier.
    """

    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == THINGSBOARD_DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one {THINGSBOARD_DEVICE_NAME} device, found {len(matches)}"
        )
    resolved = entity_id_from_item(matches[0])
    if resolved is None:
        raise ValueError(f"{THINGSBOARD_DEVICE_NAME} has no ThingsBoard ID")
    return resolved


def first_raw_timestamp(session: ThingsBoardSession, *, current_device_id: str) -> int:
    """Return the earliest retained raw Apogee timestamp.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Exact Apogee ThingsBoard device identifier.

    Returns:
        Earliest retained raw telemetry timestamp in milliseconds.

    Raises:
        ValueError: If no retained raw telemetry exists.
    """

    payload = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=(apogee_uv_records.RAW_KEY,),
        start_ts=1,
        end_ts=int(time.time() * 1000),
        limit=1,
    )
    rows = payload.get(apogee_uv_records.RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError(f"{THINGSBOARD_DEVICE_NAME} has no retained raw telemetry")
    return rows[0]["ts"]


def plan_replay_chunk(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    chunk_start: int,
    chunk_end: int,
) -> ApogeeReplayChunkPlan:
    """Read and plan one bounded ThingsBoard history chunk.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: Exact Apogee ThingsBoard device identifier.
        chunk_start: Inclusive chunk start in milliseconds.
        chunk_end: Inclusive chunk end in milliseconds.

    Returns:
        Counts, invalid evidence, and missing records for the chunk.

    Raises:
        ValueError: If the safety row limit is reached or record values conflict.
    """

    payload = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=(apogee_uv_records.RAW_KEY, apogee_uv_records.TARGET_KEY),
        start_ts=chunk_start,
        end_ts=chunk_end,
        limit=ROW_LIMIT,
    )
    raw_rows = payload.get(apogee_uv_records.RAW_KEY, [])
    existing_rows = payload.get(apogee_uv_records.TARGET_KEY, [])
    if len(raw_rows) >= ROW_LIMIT or len(existing_rows) >= ROW_LIMIT:
        raise ValueError(
            f"ThingsBoard row limit reached in {chunk_start}-{chunk_end}; use a smaller chunk"
        )
    records, invalid, present = apogee_uv_records.plan_missing_records(raw_rows, existing_rows)
    return ApogeeReplayChunkPlan(
        raw_rows=len(raw_rows),
        invalid_raw_rows=invalid,
        invalid_raw_samples=apogee_uv_records.invalid_raw_samples(raw_rows, limit=20),
        already_present_records=present,
        records=records,
    )


__all__ = [
    "ApogeeReplayChunkPlan",
    "first_raw_timestamp",
    "plan_replay_chunk",
    "resolve_device_id",
]
