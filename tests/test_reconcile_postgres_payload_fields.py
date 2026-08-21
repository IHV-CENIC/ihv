"""Matched-packet decoded-field reconciliation regressions."""

from dashboard.chirpstack.reconcile_postgres_payload_fields import (
    missing_thingsboard_values,
)
from dashboard.chirpstack.sensor_store_parity import FrameIdentity


def test_missing_thingsboard_values_uses_matched_sink_timestamp() -> None:
    records, conflicts = missing_thingsboard_values(
        [
            (
                FrameIdentity(1_000, 42),
                FrameIdentity(980, 42),
            )
        ],
        postgres_objects={980: {"temperature": 21.5, "battery": 3.4}},
        thingsboard_values={(1_000, "data_battery"): 3.4},
        keys=["data_battery", "data_temperature"],
    )

    assert records == [{"ts": 1_000, "values": {"data_temperature": 21.5}}]
    assert conflicts == []


def test_missing_thingsboard_values_rejects_existing_conflict() -> None:
    records, conflicts = missing_thingsboard_values(
        [(FrameIdentity(1_000, 42), FrameIdentity(980, 42))],
        postgres_objects={980: {"temperature": 21.5}},
        thingsboard_values={(1_000, "data_temperature"): 22.0},
        keys=["data_temperature"],
    )

    assert records == []
    assert conflicts == [
        {
            "timestamp_ms": 1_000,
            "frame_counter": 42,
            "key": "data_temperature",
            "postgres_value": 21.5,
            "thingsboard_value": 22.0,
        }
    ]
