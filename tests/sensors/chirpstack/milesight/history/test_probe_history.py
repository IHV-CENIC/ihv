"""Coverage for confirmed and range-limited Milesight history probes."""

from __future__ import annotations

import base64
from datetime import datetime, timezone

import pytest

from tests.support.chirpstack_event_test_support import FakeEvent, FakeEventStream
from sensors.chirpstack.device_event_capture import ParsedDeviceEvent
from sensors.chirpstack.history_recovery import MilesightFamily, milesight_time_range_query
from sensors.chirpstack.milesight.history.probe_history import (
    probe as probe_milesight_history,
    probe_range as probe_milesight_history_range,
)


class FakeChirpStackClient:
    """Return one matching confirmed delivery and no-data response."""

    queue_item_id = "matching-item"

    def __init__(self) -> None:
        no_data = base64.b64encode(bytes.fromhex("fc6b02")).decode()
        self.events = FakeEventStream(
            [
                FakeEvent("txack", {"queueItemId": "stale-item", "fCntDown": 1}),
                FakeEvent("txack", {"queueItemId": self.queue_item_id, "fCntDown": 2}),
                FakeEvent(
                    "up",
                    {
                        "time": "2099-01-01T00:00:00Z",
                        "data": no_data,
                        "fCnt": 3,
                        "fPort": 85,
                    },
                ),
                FakeEvent(
                    "ack",
                    {
                        "queueItemId": self.queue_item_id,
                        "acknowledged": True,
                        "fCntDown": 2,
                    },
                ),
            ]
        )

    def queue_count(self, dev_eui: str) -> int:
        """Report the required empty queue before and after capture."""
        return 0

    def stream_device_events(self, dev_eui: str, *, timeout: float) -> FakeEventStream:
        """Return deterministic event ordering with ACK after the application response."""
        return self.events

    def enqueue(self, dev_eui: str, query, *, confirmed: bool = False) -> str:
        """Require the proof path to request a confirmed downlink."""
        assert confirmed is True
        return self.queue_item_id

    def tenant_name(self) -> str:
        """Return a stable redacted tenant label."""
        return "tenant"


class FakeRangeChirpStackClient(FakeChirpStackClient):
    """Return a range acceptance, three bounded records, and delivery ACK."""

    def __init__(self) -> None:
        accepted = base64.b64encode(bytes.fromhex("fc6c00")).decode()
        readings = b"".join(
            b"\x20\xce" + timestamp.to_bytes(4, "little") + bytes.fromhex("c9036427010175")
            for timestamp in (1_666_938_125, 1_666_938_725, 1_666_939_325)
        )
        history = base64.b64encode(readings).decode()
        self.events = FakeEventStream(
            [
                FakeEvent("txack", {"queueItemId": self.queue_item_id, "fCntDown": 4}),
                FakeEvent(
                    "up",
                    {
                        "time": "2099-01-01T00:00:00Z",
                        "data": accepted,
                        "fCnt": 5,
                        "fPort": 85,
                    },
                ),
                FakeEvent(
                    "up",
                    {
                        "time": "2099-01-01T00:00:01Z",
                        "data": history,
                        "fCnt": 6,
                        "fPort": 85,
                    },
                ),
                FakeEvent(
                    "ack",
                    {
                        "queueItemId": self.queue_item_id,
                        "acknowledged": True,
                        "fCntDown": 4,
                    },
                ),
            ]
        )


def test_confirmed_probe_correlates_delivery_and_waits_for_device_ack() -> None:
    """Ignore stale events and retain the ACK that follows a terminal device response."""
    client = FakeChirpStackClient()

    report = probe_milesight_history(
        client=client,  # type: ignore[arg-type]
        dev_eui="24e124126f015410",
        family=MilesightFamily.EM500_CO2,
        timestamp=1785801957,
        capture_timeout=30,
        confirmed=True,
    )

    assert report["stream_status"] == "no-data"
    assert report["confirmed_acknowledged"] is True
    assert [item["description"] for item in report["delivery_events"]] == [
        "txack",
        "ack",
    ]
    assert report["uplinks"][0]["data"] == "fc6b02"
    assert client.events.cancelled is True


def test_probe_cancels_the_stream_when_the_tenant_lookup_fails() -> None:
    """A failure after the enqueue ends the stream at once, not at its deadline."""

    class FailingTenantClient(FakeChirpStackClient):
        def tenant_name(self) -> str:
            raise RuntimeError("tenant lookup failed")

    client = FailingTenantClient()

    with pytest.raises(RuntimeError, match="tenant lookup failed"):
        probe_milesight_history(
            client=client,  # type: ignore[arg-type]
            dev_eui="24e124126f015410",
            family=MilesightFamily.EM500_CO2,
            timestamp=1785801957,
            capture_timeout=30,
            confirmed=True,
        )

    assert client.events.cancelled is True


def test_probe_rejects_retained_uplinks_that_predate_its_queue_item() -> None:
    """Do not combine a fresh queue ACK with an old application response."""
    started = datetime(2026, 8, 4, 1, 0, tzinfo=timezone.utc)

    stale = ParsedDeviceEvent("up", {"time": "2026-08-04T00:59:59.999999999Z"})
    fresh = ParsedDeviceEvent("up", {"time": "2026-08-04T01:00:00.000000001Z"})
    malformed = ParsedDeviceEvent("up", {"time": "not-a-timestamp"})
    missing = ParsedDeviceEvent("up", {})

    assert stale.is_fresh_since(started) is False
    assert fresh.is_fresh_since(started) is True
    assert malformed.is_fresh_since(started) is False
    assert missing.is_fresh_since(started) is False


def test_confirmed_range_probe_is_hard_limited_and_captures_bounded_records() -> None:
    """Accept only a 20-minute range and wait for its three possible observations."""
    client = FakeRangeChirpStackClient()
    start = 1_666_938_125
    report = probe_milesight_history_range(
        client=client,  # type: ignore[arg-type]
        dev_eui="24e124126f015410",
        family=MilesightFamily.EM500_CO2,
        start=start,
        end=start + 20 * 60,
        capture_timeout=30,
        confirmed=True,
    )

    assert (
        report["query_payload"]
        == milesight_time_range_query(start, start + 20 * 60).payload.hex()
    )
    assert report["stream_status"] == "history-received"
    assert report["confirmed_acknowledged"] is True
    assert len(report["decoded_records"]) == 3
    with pytest.raises(ValueError, match="must not exceed 20 minutes"):
        probe_milesight_history_range(
            client=client,  # type: ignore[arg-type]
            dev_eui="24e124126f015410",
            family=MilesightFamily.EM500_CO2,
            start=start,
            end=start + 20 * 60 + 1,
            capture_timeout=30,
            confirmed=True,
        )
