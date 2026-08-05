"""Protect EM500-CO2 status-readback and RF-loss audit contracts."""

from __future__ import annotations

import base64
from datetime import datetime
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from dashboard.chirpstack import probe_em500_status
from dashboard.chirpstack import verify_em500_local_history
from dashboard.chirpstack.audit_em500_history_integrity import (
    analyze_measurement_history,
)
from dashboard.chirpstack.audit_em500_rf import analyze_frame_counters
from dashboard.chirpstack.client import ChirpStackSettings
from dashboard.chirpstack.milesight_reliability_features import TARGETS
from dashboard.chirpstack.verify_em500_local_history import _matching_records


class FakeEvents:
    """Yield a bounded status exchange and record stream cleanup."""

    def __init__(self) -> None:
        self.cancelled = False
        self.events = [
            SimpleNamespace(
                description="txack",
                body=json.dumps(
                    {
                        "time": "2099-01-01T00:00:00Z",
                        "queueItemId": "queue-1",
                        "fCntDown": 7,
                    }
                ),
            ),
            SimpleNamespace(
                description="up",
                body=json.dumps(
                    {
                        "time": "2099-01-01T00:00:00Z",
                        "fCnt": 101,
                        "fPort": 85,
                        "adr": True,
                        "dr": 3,
                        "data": base64.b64encode(bytes.fromhex("fe3901a8009001")).decode(),
                        "object": {
                            "co2_abc_calibration_schedule": {
                                "enable": "enable",
                                "period": 168,
                                "calibration_value": 400,
                            }
                        },
                    }
                ),
            ),
            SimpleNamespace(
                description="ack",
                body=json.dumps(
                    {
                        "time": "2099-01-01T00:00:01Z",
                        "queueItemId": "queue-1",
                        "acknowledged": True,
                        "fCntDown": 7,
                    }
                ),
            ),
        ]

    def __iter__(self):
        return iter(self.events)

    def cancel(self) -> None:
        self.cancelled = True


class FakeClient:
    """Provide the queue and event operations used by a status probe."""

    def __init__(self) -> None:
        self.events = FakeEvents()
        self.query = None

    def queue_count(self, _dev_eui: str) -> int:
        return 0

    def stream_device_events(self, _dev_eui: str, *, timeout: float) -> FakeEvents:
        assert timeout == 30
        return self.events

    def enqueue(self, _dev_eui: str, query, *, confirmed: bool = False) -> str:
        assert confirmed is True
        self.query = query
        return "queue-1"


def test_status_probe_captures_current_abc_configuration(monkeypatch) -> None:
    """Require a correlated ACK, decoded ABC settings, and an empty final queue."""

    client = FakeClient()
    monkeypatch.setattr(probe_em500_status, "ChirpStackClient", lambda _settings: client)
    report = probe_em500_status.probe_device_status(
        settings=ChirpStackSettings("http://localhost:8080", "secret", "tenant"),
        target=TARGETS[0],
        capture_timeout=30,
    )

    assert client.query == probe_em500_status.STATUS_QUERY
    assert report["status"] == "reported-with-calibration-state"
    assert report["confirmed_acknowledged"] is True
    assert report["decoded_status"]["co2_abc_calibration_schedule"] == {
        "enable": "enable",
        "period": 168,
        "calibration_value": 400,
    }
    assert report["queue_items_after_capture"] == 0
    assert client.events.cancelled is True


def test_status_probe_preserves_negative_calibration_readback(monkeypatch) -> None:
    """Distinguish a normal status report from calibration configuration readback."""

    client = FakeClient()
    status = client.events.events[1]
    body = json.loads(status.body)
    body["data"] = base64.b64encode(bytes.fromhex("057d9001")).decode()
    body["object"] = {"co2": 400}
    status.body = json.dumps(body)
    monkeypatch.setattr(probe_em500_status, "ChirpStackClient", lambda _settings: client)

    report = probe_em500_status.probe_device_status(
        settings=ChirpStackSettings("http://localhost:8080", "secret", "tenant"),
        target=TARGETS[0],
        capture_timeout=30,
    )

    assert report["status"] == "reported-without-calibration-state"
    assert report["calibration_state_reported"] is False
    assert report["decoded_status"] == {"co2": 400}


def test_frame_counter_audit_counts_only_skipped_counters() -> None:
    """Treat a counter jump as loss without inventing edge-window observations."""

    report = analyze_frame_counters(
        [
            {"ts": 1_000, "value": "10"},
            {"ts": 2_000, "value": "11"},
            {"ts": 5_000, "value": "14"},
        ]
    )

    assert report["received_uplinks"] == 3
    assert report["counter_span_uplinks"] == 5
    assert report["missing_uplinks"] == 2
    assert report["loss_rate"] == pytest.approx(0.4)
    assert report["gaps"][0]["previous_f_cnt"] == 11
    assert report["gaps"][0]["current_f_cnt"] == 14


def test_frame_counter_audit_rejects_resets_or_duplicates() -> None:
    """Do not report a loss rate across a reset or duplicate counter."""

    with pytest.raises(ValueError, match="monotonically"):
        analyze_frame_counters([{"ts": 1_000, "value": "10"}, {"ts": 2_000, "value": "10"}])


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

    assert _matching_records(expected, decoded) == [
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
    events = FakeEvents()
    events.events = [
        SimpleNamespace(
            description="txack",
            body=json.dumps(
                {
                    "time": "2026-08-04T22:23:31Z",
                    "queueItemId": queue_id,
                }
            ),
        ),
        SimpleNamespace(
            description="ack",
            body=json.dumps(
                {
                    "time": "2026-08-04T22:23:33Z",
                    "queueItemId": queue_id,
                    "acknowledged": True,
                }
            ),
        ),
        SimpleNamespace(
            description="up",
            body=json.dumps(
                {
                    "time": "2026-08-04T22:23:44Z",
                    "fPort": 85,
                    "data": base64.b64encode(raw).decode(),
                }
            ),
        ),
    ]

    class ResumeClient:
        def __init__(self, _settings) -> None:
            self.events = events

        def stream_device_events(self, _dev_eui: str, *, timeout: float):
            assert timeout == 30
            return self.events

        def queue_count(self, _dev_eui: str) -> int:
            return 0

    monkeypatch.setattr(verify_em500_local_history, "ChirpStackClient", ResumeClient)
    result = verify_em500_local_history._resume_target(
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


def test_live_status_report_proves_calibration_is_not_reported() -> None:
    """Protect the eight-device negative readback and empty-queue evidence."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-co2-status-readback.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["payload"] == "ff28ff"
    assert report["completed_targets"] == report["target_count"] == 8
    assert all(item["confirmed_acknowledged"] is True for item in report["results"])
    assert all(item["calibration_state_reported"] is False for item in report["results"])
    assert all(item["queue_items_after_capture"] == 0 for item in report["results"])


def test_live_history_integrity_report_covers_all_em500_co2_devices() -> None:
    """Require complete retained four-measurement bundles on all eight devices."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-co2-history-integrity.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["complete_targets"] == report["target_count"] == 8
    assert all(
        item["all_retained_observations_complete"] is True for item in report["devices"]
    )
    assert all(
        set(item["row_counts"].values()) == {item["distinct_observation_timestamps"]}
        for item in report["devices"]
    )


def test_live_rf_report_keeps_the_unit_5_pilot_provisional() -> None:
    """Protect the matched improvement without bypassing the 24-hour gate."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-co2-rf-pilot-audit.json").read_text(
            encoding="utf-8"
        )
    )
    unit_5 = next(item for item in report["devices"] if item["name"].endswith("-5"))

    assert report["minimum_window_complete"] is False
    assert unit_5["pre_matched"]["missing_uplinks"] == 11
    assert unit_5["post_matched"]["missing_uplinks"] == 1
    assert set(unit_5["post_available"]["data_rate_counts"]) == {"2"}


def test_live_local_history_report_matches_all_eight_devices() -> None:
    """Require exact-value device-history proof and empty final queues."""

    report = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/em500-co2-local-history-verification.json"
        ).read_text(encoding="utf-8")
    )

    assert report["verified_targets"] == report["target_count"] == 8
    assert all(item["verified"] is True for item in report["results"])
    assert all(item["probe"]["confirmed_acknowledged"] is True for item in report["results"])
    assert all(item["probe"]["queue_items_after_capture"] == 0 for item in report["results"])
    assert all(item["matches"][0]["values_match"] is True for item in report["results"])
    assert all(
        item["matches"][0]["timestamp_difference_ms"] <= 60_000 for item in report["results"]
    )
