"""Coverage for Milesight feature policy and guarded rollout owners."""

from __future__ import annotations

import base64
from pathlib import Path

import grpc
import pytest

from chirpstack_event_test_support import FakeEvent, FakeEventStream


from dashboard.chirpstack import milesight_reliability_rollout
from dashboard.chirpstack.client import ChirpStackSettings
from dashboard.chirpstack.milesight_reliability_policy import (
    EM500_CO2_TARGETS,
    FEATURE_COMMANDS,
    FEATURE_RESPONSES,
    TARGETS,
    milesight_feature_downlink,
)
from dashboard.chirpstack.milesight_reliability_rollout import apply_feature_to_device


def _rpc_error(code: grpc.StatusCode) -> grpc.RpcError:
    """Build one gRPC failure carrying the given status code."""

    error = grpc.RpcError()
    error.code = lambda: code
    return error


class FakeFeatureRolloutClient:
    """Return correlated command receipt and optional fresh rejoin evidence."""

    feature = "data-storage"

    def __init__(self, settings) -> None:
        payloads = [
            FakeEvent("txack", {"queueItemId": "item", "fCntDown": 7}),
            FakeEvent(
                "ack",
                {"queueItemId": "item", "fCntDown": 7, "acknowledged": True},
            ),
        ]
        response = FEATURE_RESPONSES[self.feature]
        payloads.append(
            FakeEvent(
                "up",
                {
                    "time": "2999-01-01T00:00:00Z",
                    "data": base64.b64encode(response).decode("ascii"),
                },
            )
        )
        self.events = FakeEventStream(payloads)

    def queue_count(self, dev_eui: str) -> int:
        """Report an idle queue."""
        return 0

    def stream_device_events(self, dev_eui: str, *, timeout: float):
        """Return deterministic correlated events."""
        return self.events

    def enqueue(self, dev_eui: str, query, *, confirmed: bool = False) -> str:
        """Require the documented command and confirmed delivery."""
        assert confirmed is True
        assert query == milesight_feature_downlink(self.feature)
        return "item"


def test_milesight_reliability_owns_the_exact_co2_fleet_projection() -> None:
    """Keep EM500-CO2 consumers aligned with the managed fleet definition."""

    assert [target.name for target in EM500_CO2_TARGETS] == [
        f"EM500-CO2-915M-{unit}" for unit in range(1, 9)
    ]
    assert all(target.family == "em500-co2" for target in EM500_CO2_TARGETS)


def test_milesight_reliability_commands_match_documented_fport_85_payloads() -> None:
    """Keep storage, retransmission, and Rejoin Mode as separate auditable settings."""
    assert milesight_feature_downlink("data-storage").payload.hex() == "ff6801"
    assert milesight_feature_downlink("data-retransmission").payload.hex() == "ff6901"
    assert milesight_feature_downlink("rejoin-mode").payload.hex() == "7e05090050da01017e"
    assert {milesight_feature_downlink(feature).f_port for feature in FEATURE_COMMANDS} == {85}
    with pytest.raises(ValueError, match="Unsupported Milesight"):
        milesight_feature_downlink("unknown")


def test_milesight_reliability_has_no_mixed_feature_owner() -> None:
    """Keep policy consumers independent of authenticated rollout execution."""
    module = (
        Path(__file__).parents[1]
        / "dashboard"
        / "chirpstack"
        / "milesight_reliability_features.py"
    )

    assert not module.exists()


@pytest.mark.parametrize(
    ("feature", "status", "fresh_join"),
    [
        ("data-storage", "enabled-and-acknowledged", False),
        ("data-retransmission", "enabled-and-acknowledged", False),
        ("rejoin-mode", "enabled-and-acknowledged", False),
    ],
)
def test_feature_apply_correlates_ack_and_device_response(
    monkeypatch,
    feature: str,
    status: str,
    fresh_join: bool,
) -> None:
    """Prove radio receipt without conflating a Rejoin reply with a fresh join."""
    FakeFeatureRolloutClient.feature = feature
    monkeypatch.setattr(
        milesight_reliability_rollout,
        "ChirpStackClient",
        FakeFeatureRolloutClient,
    )

    report = apply_feature_to_device(
        settings=ChirpStackSettings("http://example.test:8080", "key", "tenant"),
        target=TARGETS[0],
        feature=feature,
        capture_timeout=30,
    )

    assert report["status"] == status
    assert report["confirmed_acknowledged"] is True
    assert report["fresh_join_observed"] is fresh_join
    assert report["feature_echo_observed"] is True
    assert report["queue_items_after_capture"] == 0
    assert [item["description"] for item in report["delivery_events"]] == [
        "txack",
        "ack",
    ]


class _RecordingRolloutClient:
    """Serve one scripted event stream and record the queue checks around it."""

    queue_before = 0
    events: FakeEventStream

    def __init__(self, settings) -> None:
        del settings

    def queue_count(self, dev_eui: str) -> int:
        """Report the configured pending downlink count."""
        del dev_eui
        return type(self).queue_before

    def stream_device_events(self, dev_eui: str, *, timeout: float):
        """Return the scripted stream without contacting ChirpStack."""
        del dev_eui, timeout
        return type(self).events

    def enqueue(self, dev_eui: str, query, *, confirmed: bool = False) -> str:
        """Accept the confirmed downlink and return its queue identifier."""
        del dev_eui, query
        assert confirmed is True
        return "item"


def _apply(monkeypatch, *, feature: str = "data-storage"):
    """Run one rollout against the recording client."""
    monkeypatch.setattr(
        milesight_reliability_rollout,
        "ChirpStackClient",
        _RecordingRolloutClient,
    )
    return apply_feature_to_device(
        settings=ChirpStackSettings("http://example.test:8080", "key", "tenant"),
        target=TARGETS[0],
        feature=feature,
        capture_timeout=30,
    )


def test_feature_apply_refuses_a_device_with_a_pending_downlink(monkeypatch) -> None:
    """Stop before queuing when an earlier downlink is still pending."""
    _RecordingRolloutClient.queue_before = 2
    _RecordingRolloutClient.events = FakeEventStream([])

    with pytest.raises(ValueError, match="queue is not empty: 2"):
        _apply(monkeypatch)

    assert _RecordingRolloutClient.events.cancelled is False
    _RecordingRolloutClient.queue_before = 0


def test_feature_apply_records_a_fresh_join_without_a_feature_echo(monkeypatch) -> None:
    """Report an unacknowledged capture and keep a rejoin out of the echo evidence."""
    _RecordingRolloutClient.queue_before = 0
    _RecordingRolloutClient.events = FakeEventStream(
        [
            FakeEvent("join", {"time": "2999-01-01T00:00:00Z"}),
            FakeEvent("up", {"time": "1999-01-01T00:00:00Z", "data": ""}),
        ]
    )

    report = _apply(monkeypatch)

    assert report["status"] == "waiting"
    assert report["fresh_join_observed"] is True
    assert report["feature_echo_observed"] is False
    assert report["confirmed_acknowledged"] is False
    assert [item["description"] for item in report["fresh_device_events"]] == ["join"]
    assert _RecordingRolloutClient.events.cancelled is True


def test_feature_apply_reports_an_expired_capture_deadline(monkeypatch) -> None:
    """Record a deadline instead of failing, and still cancel the stream."""

    class _DeadlineStream(FakeEventStream):
        """Raise the expected deadline once playback begins."""

        def __iter__(self):
            raise _rpc_error(grpc.StatusCode.DEADLINE_EXCEEDED)

    _RecordingRolloutClient.queue_before = 0
    _RecordingRolloutClient.events = _DeadlineStream([])

    report = _apply(monkeypatch)

    assert report["status"] == "deadline-exceeded"
    assert report["delivery_events"] == []
    assert _RecordingRolloutClient.events.cancelled is True


def test_feature_apply_propagates_a_non_deadline_stream_failure(monkeypatch) -> None:
    """Never mask an unexpected ChirpStack failure as a capture timeout."""

    class _FailingStream(FakeEventStream):
        """Raise a failure that is not the bounded capture deadline."""

        def __iter__(self):
            raise _rpc_error(grpc.StatusCode.UNAVAILABLE)

    _RecordingRolloutClient.queue_before = 0
    _RecordingRolloutClient.events = _FailingStream([])

    with pytest.raises(grpc.RpcError):
        _apply(monkeypatch)

    assert _RecordingRolloutClient.events.cancelled is True
