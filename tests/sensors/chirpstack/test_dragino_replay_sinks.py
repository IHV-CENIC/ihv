"""Guard noncanonical SE01 candidates against duplicate or conflicting sources."""

from __future__ import annotations

import json

from sensors.chirpstack.dragino_replay_sinks import (
    CANDIDATE_KEY,
    candidate_json,
    candidate_slot_ms,
    decide_candidate,
    influx_line,
    thingsboard_batch,
)
from sensors.chirpstack.dragino_se01_replay_plan import RecoveredObservation


def _item() -> RecoveredObservation:
    return RecoveredObservation(
        device_name="SE01-LS-1",
        source_event_id="history-uplink-7",
        source_entry_index=2,
        source_arrival_ms=1_780_001_000_000,
        source_entry_sha256="a" * 64,
        embedded_timestamp_ms=1_780_000_500_000,
        estimated_timestamp_ms=1_780_000_000_000,
        values={
            "data_water_SOIL": 14.47,
            "data_temp_SOIL": 21.44,
            "data_conduct_SOIL": 34,
        },
        clock_holdout_error_ms=1_167,
    )


def test_empty_slot_writes_and_same_source_skips() -> None:
    """Write a candidate to an empty slot and skip a stored copy from the same source."""
    item = _item()
    assert decide_candidate(item, [], canonical_rows={}).state == "write"
    row = thingsboard_batch(item)[0]
    assert row["ts"] == candidate_slot_ms(item)
    stored = row["values"][CANDIDATE_KEY]
    assert decide_candidate(item, [(row["ts"], stored)], canonical_rows={}).state == "skip"
    assert json.loads(stored)["sample_time_proven"] is False


def test_refreshed_clock_estimate_keeps_source_identity() -> None:
    """Treat a refreshed clock estimate for the same source entry as already stored."""
    item = _item()
    changed = RecoveredObservation(
        **{**item.__dict__, "estimated_timestamp_ms": item.estimated_timestamp_ms + 400}
    )
    rows = [(candidate_slot_ms(item), candidate_json(item))]
    assert decide_candidate(changed, rows, canonical_rows={}).state == "skip"


def test_nearby_canonical_or_duplicate_candidate_is_conflict() -> None:
    """Report a conflict for a canonical row within 30 seconds or two rows in one slot."""
    item = _item()
    for offset in (-30_000, 0, 30_000):
        canonical = {"data_water_SOIL": [(item.estimated_timestamp_ms + offset, 14.47)]}
        assert decide_candidate(item, [], canonical_rows=canonical).state == "conflict"
    row = (candidate_slot_ms(item), candidate_json(item))
    assert decide_candidate(item, [row, row], canonical_rows={}).state == "conflict"


def test_different_source_or_value_is_conflict() -> None:
    """Report a conflict when a stored candidate has another source or other values."""
    item = _item()
    changed = json.loads(candidate_json(item))
    changed["source_event_id"] = "different-uplink"
    rows = [(candidate_slot_ms(item), json.dumps(changed))]
    assert decide_candidate(item, rows, canonical_rows={}).state == "conflict"
    changed["source_event_id"] = item.source_event_id
    changed["values"]["data_water_SOIL"] = 15.0
    rows = [(candidate_slot_ms(item), json.dumps(changed))]
    assert decide_candidate(item, rows, canonical_rows={}).state == "conflict"


def test_influx_uses_separate_measurement_and_arrival_slot() -> None:
    """Write Influx candidates to their own measurement at the arrival slot, not as uplinks."""
    item = _item()
    line = influx_line(item, application_name="SE01-LS-1", dev_eui="0011223344556677")
    assert line.startswith("device_history_recovery_candidate,")
    assert "time_quality=estimated" in line
    assert "history-uplink-7" in line
    assert line.endswith(f" {candidate_slot_ms(item) * 1_000_000}")
    assert "device_frmpayload_" not in line
