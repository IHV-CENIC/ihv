"""Pure sink policy for SE01 history candidates kept outside canonical telemetry."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Literal

from sensors.chirpstack.dragino_se01_replay_plan import RecoveredObservation
from sensors.influxdb.line_protocol import render_line


CANDIDATE_KEY = "history_recovery_candidate"
CANDIDATE_MEASUREMENT = "device_history_recovery_candidate"
CANONICAL_KEYS = ("data_water_SOIL", "data_temp_SOIL", "data_conduct_SOIL")
CONFLICT_WINDOW_MS = 30_000
CandidateState = Literal["write", "skip", "conflict"]


@dataclass(frozen=True)
class SinkDecision:
    """One sink's closed decision about a candidate record."""

    state: CandidateState
    detail: str


def candidate_slot_ms(item: RecoveredObservation) -> int:
    """Give each entry a deterministic store time near its known arrival time."""

    return item.source_arrival_ms + item.source_entry_index


def candidate_record(item: RecoveredObservation) -> dict[str, object]:
    """Retain exact source identity, values, and clearly qualified time estimate."""

    if set(item.values) != set(CANONICAL_KEYS):
        raise ValueError("SE01 candidate must have exactly three soil values")
    return {
        "source_event_id": item.source_event_id,
        "source_entry_index": item.source_entry_index,
        "source_entry_sha256": item.source_entry_sha256,
        "source_arrival_ms": item.source_arrival_ms,
        "embedded_timestamp_ms": item.embedded_timestamp_ms,
        "estimated_sample_time_ms": item.estimated_timestamp_ms,
        "clock_holdout_error_ms": item.clock_holdout_error_ms,
        "sample_time_proven": False,
        "values": item.values,
    }


def candidate_json(item: RecoveredObservation) -> str:
    """Encode a candidate as one stable sink value."""

    return json.dumps(candidate_record(item), sort_keys=True, separators=(",", ":"))


def decide_candidate(
    item: RecoveredObservation,
    rows: list[tuple[int, object]],
    *,
    canonical_rows: dict[str, list[tuple[int, object]]],
) -> SinkDecision:
    """Reject nearby canonical data and skip only the same retained source entry."""

    target = item.estimated_timestamp_ms
    if any(
        target - CONFLICT_WINDOW_MS <= timestamp <= target + CONFLICT_WINDOW_MS
        for values in canonical_rows.values()
        for timestamp, _value in values
    ):
        return SinkDecision("conflict", "canonical row exists near estimated time")
    if len(rows) > 1:
        return SinkDecision("conflict", "multiple candidate rows share one slot")
    if not rows:
        return SinkDecision("write", "candidate source entry is absent")
    timestamp, raw = rows[0]
    if timestamp != candidate_slot_ms(item) or not isinstance(raw, str):
        return SinkDecision("conflict", "candidate slot or value is invalid")
    try:
        stored = json.loads(raw)
    except json.JSONDecodeError:
        return SinkDecision("conflict", "candidate value is not JSON")
    if not isinstance(stored, dict):
        return SinkDecision("conflict", "candidate value is not an object")
    expected = candidate_record(item)
    stable_fields = (
        "source_event_id",
        "source_entry_index",
        "source_entry_sha256",
        "source_arrival_ms",
        "embedded_timestamp_ms",
        "values",
    )
    if any(stored.get(key) != expected[key] for key in stable_fields):
        return SinkDecision("conflict", "candidate source identity or values differ")
    if stored.get("sample_time_proven") is not False:
        return SinkDecision("conflict", "candidate time quality differs")
    return SinkDecision("skip", "same source entry already recorded")


def thingsboard_batch(item: RecoveredObservation) -> list[dict[str, Any]]:
    """Write one noncanonical JSON candidate at its deterministic arrival slot."""

    return [{"ts": candidate_slot_ms(item), "values": {CANDIDATE_KEY: candidate_json(item)}}]


def influx_line(
    item: RecoveredObservation,
    *,
    application_name: str,
    dev_eui: str,
) -> str:
    """Write one noncanonical candidate with source and time quality in its value."""

    return render_line(
        CANDIDATE_MEASUREMENT,
        {
            "application_name": application_name,
            "dev_eui": dev_eui,
            "device_name": item.device_name,
            "f_port": "3",
            "time_quality": "estimated",
        },
        {"record": candidate_json(item)},
        candidate_slot_ms(item) * 1_000_000,
    )


__all__ = [
    "CANDIDATE_KEY",
    "CANDIDATE_MEASUREMENT",
    "CANONICAL_KEYS",
    "CONFLICT_WINDOW_MS",
    "SinkDecision",
    "candidate_json",
    "candidate_record",
    "candidate_slot_ms",
    "decide_candidate",
    "influx_line",
    "thingsboard_batch",
]
