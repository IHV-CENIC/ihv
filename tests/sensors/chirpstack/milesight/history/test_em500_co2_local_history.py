"""Protect the EM500-CO2 local history integrity, matching, and resume."""

from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path

from sensors.chirpstack.milesight.history import em500_local_history_comparison
from sensors.chirpstack.milesight.history import em500_local_history_resume
from sensors.chirpstack.milesight.history import verify_em500_local_history
from sensors.chirpstack.milesight.history.audit_em500_history_integrity import (
    analyze_measurement_history,
)
from sensors.chirpstack.client import ChirpStackSettings
from sensors.chirpstack.milesight.reliability_policy import TARGETS
from tests.support.chirpstack_event_test_support import (
    FakeChirpStackEventClient,
    FakeEvent,
    FakeEventStream,
)


def test_history_integrity_requires_all_measurements_at_every_timestamp() -> None:
    """Report a partial telemetry write without treating other rows as damaged."""

    report = analyze_measurement_history(
        {
            "data_co2": [{"ts": 1, "value": "400"}, {"ts": 2, "value": "401"}],
            "data_pressure": [{"ts": 1, "value": "1000"}, {"ts": 2, "value": "999"}],
            "data_temperature": [{"ts": 1, "value": "20"}],
            "data_humidity": [{"ts": 1, "value": "50"}, {"ts": 2, "value": "51"}],
        }
    )

    assert report["distinct_observation_timestamps"] == 2
    assert report["complete_observation_timestamps"] == 1
    assert report["missing_values_by_key"]["data_temperature"] == 1
    assert report["all_retained_observations_complete"] is False


def test_local_history_matching_uses_values_within_device_clock_tolerance() -> None:
    """Prefer the identical record when a closer unrelated record is also returned."""

    expected = [
        {
            "ts": 100_000,
            "values": {
                "data_co2": 400,
                "data_pressure": 1000.0,
                "data_temperature": 20.0,
                "data_humidity": 50.0,
            },
        }
    ]
    decoded = [
        {"ts": 105_000, "values": {**expected[0]["values"], "data_co2": 401}},
        {"ts": 123_000, "values": expected[0]["values"]},
    ]

    assert em500_local_history_comparison.match_history_records(expected, decoded) == [
        {
            "thingsboard_timestamp_ms": 100_000,
            "device_timestamp_ms": 123_000,
            "timestamp_difference_ms": 23_000,
            "values_match": True,
        }
    ]


def test_local_history_resume_preserves_the_existing_queue_item(monkeypatch) -> None:
    """Finish a retained pending capture without requiring an enqueue operation."""

    queue_id = "existing-queue-item"
    raw = bytes.fromhex("20ceb65a726a4e015727370154")
    events = FakeEventStream(
        [
            FakeEvent(
                description="txack",
                body={
                    "time": "2026-08-04T22:23:31Z",
                    "queueItemId": queue_id,
                },
            ),
            FakeEvent(
                description="ack",
                body={
                    "time": "2026-08-04T22:23:33Z",
                    "queueItemId": queue_id,
                    "acknowledged": True,
                },
            ),
            FakeEvent(
                description="up",
                body={
                    "time": "2026-08-04T22:23:44Z",
                    "fPort": 85,
                    "data": base64.b64encode(raw).decode(),
                },
            ),
        ]
    )
    client = FakeChirpStackEventClient(events, expected_timeout=30)

    monkeypatch.setattr(
        em500_local_history_resume,
        "ChirpStackClient",
        lambda _settings: client,
    )
    result = em500_local_history_resume.resume_target_history(
        settings=ChirpStackSettings("http://localhost:8080", "secret", "tenant"),
        result={
            "name": "EM500-CO2-915M-7",
            "dev_eui": TARGETS[6].dev_eui,
            "expected_thingsboard_observations": [
                {
                    "ts": 1785879201935,
                    "values": {
                        "data_co2": 334,
                        "data_humidity": 42.0,
                        "data_pressure": 1007.1,
                        "data_temperature": 31.1,
                    },
                }
            ],
            "probe": {
                "queue_item_id": queue_id,
                "confirmed_acknowledged": None,
                "delivery_events": [],
                "uplinks": [],
                "decoded_records": [],
                "stream_status": "deadline_exceeded",
                "queue_items_after_capture": 1,
            },
            "verified": False,
        },
        capture_started_at=datetime.fromisoformat("2026-08-04T22:00:00+00:00"),
        capture_timeout=30,
    )

    assert result["probe"]["queue_item_id"] == queue_id
    assert result["verified"] is True
    assert events.cancelled is True


def test_local_history_direct_owners_stay_out_of_fleet_orchestration() -> None:
    """Prevent comparison and resume implementations returning to the command module."""

    source = Path(verify_em500_local_history.__file__).read_text(encoding="utf-8")

    assert verify_em500_local_history.__all__ == ["verify_fleet_history"]
    for moved_definition in (
        "def _matching_records(",
        "def _finalize_result(",
        "def _resume_target(",
        "def resume_fleet_history(",
    ):
        assert moved_definition not in source
