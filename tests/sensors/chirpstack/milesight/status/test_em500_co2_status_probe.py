"""Protect the EM500-CO2 status readback, resume, and event correlation."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from sensors.chirpstack.milesight.status import em500_status_resume
from sensors.chirpstack.milesight.status import em500_status_stream
from sensors.chirpstack.milesight.status import probe_em500_status
from sensors.chirpstack.client import ChirpStackSettings
from sensors.chirpstack.milesight.reliability_policy import TARGETS
from tests.support.chirpstack_event_test_support import (
    FakeChirpStackEventClient,
    FakeEvent,
    FakeEventStream,
)


class FakeClient(FakeChirpStackEventClient):
    """Provide the queue and event operations used by a status probe."""

    def __init__(self) -> None:
        super().__init__(
            FakeEventStream(
                [
                    FakeEvent(
                        description="txack",
                        body={
                            "time": "2099-01-01T00:00:00Z",
                            "queueItemId": "queue-1",
                            "fCntDown": 7,
                        },
                    ),
                    FakeEvent(
                        description="up",
                        body={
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
                        },
                    ),
                    FakeEvent(
                        description="ack",
                        body={
                            "time": "2099-01-01T00:00:01Z",
                            "queueItemId": "queue-1",
                            "acknowledged": True,
                            "fCntDown": 7,
                        },
                    ),
                ]
            ),
            expected_timeout=30,
        )
        self.query = None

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
    status = client.events[1]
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
    txack = json.loads(client.events[0].body)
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
