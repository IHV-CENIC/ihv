"""Protect EM500-CO2 status-readback and RF-loss audit contracts."""

from __future__ import annotations

import base64
from datetime import datetime
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from dashboard.chirpstack import audit_em500_dr2_extension
from dashboard.chirpstack import audit_em500_rf
from dashboard.chirpstack import em500_dr2_uplink_evidence
from dashboard.chirpstack import em500_local_history_comparison
from dashboard.chirpstack import em500_local_history_resume
from dashboard.chirpstack import em500_rf_extension_audit
from dashboard.chirpstack import em500_rf_window_analysis
from dashboard.chirpstack import em500_status_resume
from dashboard.chirpstack import em500_status_stream
from dashboard.chirpstack import probe_em500_status
from dashboard.chirpstack import verify_em500_local_history
from dashboard.chirpstack.audit_em500_history_integrity import (
    analyze_measurement_history,
)
from dashboard.chirpstack.client import ChirpStackSettings
from dashboard.chirpstack.milesight_reliability_features import TARGETS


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


def test_status_resume_reuses_queue_identity_and_deduplicates_evidence(monkeypatch) -> None:
    """Use the same capture state machine without enqueueing or duplicating retained events."""

    client = FakeClient()
    txack = json.loads(client.events.events[0].body)
    pending = {
        "name": TARGETS[0].name,
        "dev_eui": TARGETS[0].dev_eui,
        "capture_started_at": "2098-12-31T23:59:59Z",
        "queue_item_id": "queue-1",
        "f_port": 85,
        "payload": "ff28ff",
        "confirmed": True,
        "delivery_events": [
            {
                "description": "txack",
                "time": txack["time"],
                "queue_item_id": txack["queueItemId"],
                "acknowledged": txack.get("acknowledged"),
                "f_cnt_down": txack.get("fCntDown"),
                "gateway_id": txack.get("gatewayId"),
            }
        ],
        "status_uplinks": [],
        "decoded_status": {},
        "status": "deadline-exceeded",
        "confirmed_acknowledged": False,
        "gateway_transmitted": True,
        "response_observed": False,
        "calibration_state_reported": False,
        "queue_items_after_capture": 1,
    }
    monkeypatch.setattr(em500_status_resume, "ChirpStackClient", lambda _settings: client)

    report = em500_status_resume.resume_device_status(
        settings=ChirpStackSettings("http://localhost:8080", "secret", "tenant"),
        pending=pending,
        capture_timeout=30,
    )

    assert report["status"] == "reported-with-calibration-state"
    assert [item["description"] for item in report["delivery_events"]] == [
        "txack",
        "ack",
    ]
    assert len(report["status_uplinks"]) == 1
    assert report["queue_items_after_capture"] == 0
    assert client.query is None


def test_status_probe_keeps_event_correlation_out_of_cli_orchestration() -> None:
    """Protect direct stream/resume owners and prevent state loops returning to the CLI."""

    query_source = Path(probe_em500_status.__file__).read_text(encoding="utf-8")
    stream_source = Path(em500_status_stream.__file__).read_text(encoding="utf-8")

    assert "MilesightStatusProbeCapture(" in stream_source
    assert probe_em500_status.__all__ == [
        "CO2_TARGETS",
        "STATUS_QUERY",
        "probe_device_status",
        "probe_fleet_status",
    ]
    for moved_definition in (
        "def _capture_status_stream(",
        "def resume_device_status(",
        "def resume_fleet_status(",
    ):
        assert moved_definition not in query_source
    for retired_helper in (
        "def _captured_delivery(",
        "def _captured_uplink(",
        "def _event_is_fresh(",
        "CALIBRATION_FIELDS",
    ):
        assert retired_helper not in stream_source


def test_frame_counter_audit_counts_only_skipped_counters() -> None:
    """Treat a counter jump as loss without inventing edge-window observations."""

    report = em500_rf_window_analysis.analyze_frame_counters(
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
        em500_rf_window_analysis.analyze_frame_counters(
            [{"ts": 1_000, "value": "10"}, {"ts": 2_000, "value": "10"}]
        )


def test_dr2_extension_audit_correlates_chirpstack_and_thingsboard() -> None:
    """Use one exact frame and timestamp as the independent 24-hour window boundary."""

    target = next(item for item in TARGETS if item.name.endswith("-6"))
    event = {
        "time": "2026-08-05T18:42:35.100000Z",
        "fCnt": 4037,
        "dr": 2,
        "deviceInfo": {
            "deviceName": target.name,
            "devEui": target.dev_eui,
            "deviceProfileId": "pilot-profile",
        },
        "rxInfo": [{"gatewayId": "gateway-1", "rssi": -112, "snr": -2.5}],
    }
    timestamp_ms = 1_785_955_355_200
    rows = {
        "f_cnt": [{"ts": timestamp_ms, "value": 4037}],
        "dr": [{"ts": timestamp_ms, "value": 2}],
        "rssi": [{"ts": timestamp_ms, "value": -112}],
        "snr": [{"ts": timestamp_ms, "value": -2.5}],
    }

    report = em500_dr2_uplink_evidence.correlate_uplink(
        target=target,
        event=event,
        rows=rows,
        pilot_profile_id="pilot-profile",
        not_before=datetime.fromisoformat("2026-08-05T18:39:49+00:00"),
    )

    assert report["confirmed"] is True
    assert report["dr2_uplink"]["f_cnt"] == 4037
    assert report["evaluation_window"] == {
        "start": "2026-08-05T18:42:35.200000Z",
        "evaluate_after": "2026-08-06T18:42:35.200000Z",
    }

    event["dr"] = 3
    assert (
        em500_dr2_uplink_evidence.correlate_uplink(
            target=target,
            event=event,
            rows=rows,
            pilot_profile_id="pilot-profile",
            not_before=datetime.fromisoformat("2026-08-05T18:39:49+00:00"),
        )["confirmed"]
        is False
    )


def test_dr2_runtime_command_delegates_uplink_evidence_ownership() -> None:
    """Keep retained-event selection and correlation out of fleet orchestration."""

    source = Path(audit_em500_dr2_extension.__file__).read_text(encoding="utf-8")

    assert audit_em500_dr2_extension.__all__ == ["audit_extension", "main"]
    for moved_definition in (
        "def parse_timestamp(",
        "def latest_uplink_after(",
        "def _matching_row(",
        "def correlate_uplink(",
    ):
        assert moved_definition not in source
    assert "em500_dr2_uplink_evidence.latest_uplink_after(" in source
    assert "em500_dr2_uplink_evidence.correlate_uplink(" in source


def test_extension_rf_audit_requires_two_confirmed_device_boundaries(tmp_path: Path) -> None:
    """Load independent unit 6 and 8 windows only from complete runtime proof."""

    proof = tmp_path / "extension.json"
    proof.write_text(
        json.dumps(
            {
                "result": "both-dr2-uplinks-confirmed",
                "devices": [
                    {
                        "device": {"name": "EM500-CO2-915M-6"},
                        "confirmed": True,
                        "evaluation_window": {"start": "2026-08-05T18:42:37.205Z"},
                    },
                    {
                        "device": {"name": "EM500-CO2-915M-8"},
                        "confirmed": True,
                        "evaluation_window": {"start": "2026-08-05T18:50:04.183Z"},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    assert em500_rf_extension_audit.extension_pilot_starts(proof) == {
        "EM500-CO2-915M-6": datetime.fromisoformat("2026-08-05T18:42:37.205+00:00"),
        "EM500-CO2-915M-8": datetime.fromisoformat("2026-08-05T18:50:04.183+00:00"),
    }

    payload = json.loads(proof.read_text(encoding="utf-8"))
    payload["devices"][1]["confirmed"] = False
    proof.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="missing a confirmed target"):
        em500_rf_extension_audit.extension_pilot_starts(proof)


def test_rf_audit_command_delegates_window_and_extension_ownership() -> None:
    """Keep shared analysis and extension policy out of the command owner."""

    source = Path(audit_em500_rf.__file__).read_text(encoding="utf-8")

    assert audit_em500_rf.__all__ == ["PILOT_STARTED_AT", "audit_rf", "main"]
    for moved_definition in (
        "def analyze_frame_counters(",
        "def _radio_summary(",
        "def collect_rf_window(",
        "def extension_pilot_starts(",
        "def audit_extension_rf(",
    ):
        assert moved_definition not in source
    assert "em500_rf_window_analysis.collect_rf_window(" in source
    assert "em500_rf_extension_audit.audit_extension_rf(" in source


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

    monkeypatch.setattr(em500_local_history_resume, "ChirpStackClient", ResumeClient)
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


def test_live_rf_report_proves_the_unit_5_pilot_improved_at_24_hours() -> None:
    """Protect the completed matched result and effective DR2 evidence."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-co2-rf-pilot-audit.json").read_text(
            encoding="utf-8"
        )
    )
    unit_5 = next(item for item in report["devices"] if item["name"].endswith("-5"))

    assert report["minimum_window_complete"] is True
    assert report["matched_window_hours"] == 24
    assert report["conclusion"] == "improved"
    assert unit_5["pre_matched"]["missing_uplinks"] == 25
    assert unit_5["post_matched"]["missing_uplinks"] == 13
    assert unit_5["post_matched"]["loss_rate"] < unit_5["pre_matched"]["loss_rate"]
    assert set(unit_5["post_available"]["data_rate_counts"]) == {"2"}


def test_live_dr2_extension_evidence_is_bounded_and_correlated() -> None:
    """Protect profile reconciliation, exact assignments, and both DR2 boundaries."""

    reconciliation = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/em500-co2-dr2-profile-reconciliation.json"
        ).read_text(encoding="utf-8")
    )
    assert reconciliation["profile_reconciliation_fields"] == [
        "description",
        "measurements",
    ]
    assert reconciliation["profile_reconciled"] is True
    assert reconciliation["device_updated"] is False
    assert reconciliation["rollback_performed"] is False
    assert all(count == 0 for count in reconciliation["queues_after"].values())

    applied = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/em500-co2-dr2-extension-apply.json"
        ).read_text(encoding="utf-8")
    )
    assert applied["updated_devices"] == [
        "EM500-CO2-915M-6",
        "EM500-CO2-915M-8",
    ]
    assert applied["profile_reconciliation_required"] is False
    assert applied["rollback_performed"] is False
    assert all(count == 0 for count in applied["queues_after"].values())

    runtime = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/em500-co2-dr2-extension-runtime.json"
        ).read_text(encoding="utf-8")
    )
    assert runtime["result"] == "both-dr2-uplinks-confirmed"
    assert all(count == 0 for count in runtime["queues"].values())
    assert {item["device"]["name"] for item in runtime["devices"]} == {
        "EM500-CO2-915M-6",
        "EM500-CO2-915M-8",
    }
    for item in runtime["devices"]:
        assert item["confirmed"] is True
        assert all(item["checks"].values())
        assert item["dr2_uplink"]["dr"] == 2
        assert item["dr2_uplink"]["f_cnt"] == 4038
        assert item["evaluation_window"]["start"] == item["dr2_uplink"]["thingsboard_time"]

    rf = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/em500-co2-dr2-extension-rf-audit.json"
        ).read_text(encoding="utf-8")
    )
    assert rf["minimum_windows_complete"] is True
    assert rf["conclusion"] == "all-improved"
    assert all(item["loss_rate_improved"] is True for item in rf["devices"])
    assert all(
        item["post_matched"]["loss_rate"] < item["pre_matched"]["loss_rate"]
        for item in rf["devices"]
    )
    assert all(
        set(item["post_available"]["data_rate_counts"]) == {"2"} for item in rf["devices"]
    )


def test_live_lorawan_rf_audit_preserves_the_fleet_boundary() -> None:
    """Protect the complete RF inventory, gateway evidence, and power-observability limit."""

    report = json.loads(
        Path("dashboard/chirpstack/reconciliation/lorawan-fleet-rf-audit.json").read_text(
            encoding="utf-8"
        )
    )

    assert len(report["devices"]) == 27
    assert sum(report["classification_counts"].values()) == 27
    assert report["gateway"]["configured_gateway_count"] == 1
    gateway = report["gateway"]["gateways"][0]
    assert gateway["state"] == "ONLINE"
    assert len(gateway["received_packets_by_frequency"]) == 8
    assert all(item["adr_algorithm_id"] for item in report["devices"])
    assert report["power_assessment"]["actual_device_tx_power_observable"] is False
    assert report["interference_assessment"]["broad_interference_observed"] is False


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
