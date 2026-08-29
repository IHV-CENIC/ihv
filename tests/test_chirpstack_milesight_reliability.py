"""Coverage for Milesight feature policy and guarded rollout owners."""

from __future__ import annotations

import base64
from pathlib import Path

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
