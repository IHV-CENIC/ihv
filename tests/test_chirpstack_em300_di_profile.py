"""Tests for the canonical EM300-DI profile identity and decoder contract."""

from __future__ import annotations

from dashboard.chirpstack.milesight_profile_decoder import load_pinned_decoder
from dashboard.chirpstack.sync_em300_di_profile import (
    PROFILE_CONTRACT,
    validate_decoder,
)


def test_pinned_official_decoder_matches_hash_and_samples() -> None:
    """Lock the repo copy to Milesight's reviewed source and payload contract."""

    script = load_pinned_decoder(PROFILE_CONTRACT)
    outputs = validate_decoder(script)

    assert outputs["milesight_readme"]["history"] == [
        {
            "timestamp": 1665561758,
            "temperature": 27.2,
            "humidity": 46.5,
            "gpio_type": "counter",
            "pulse": 256,
        }
    ]
    assert outputs["current_conversion"] == {
        "battery": 76,
        "temperature": 20.7,
        "humidity": 48,
        "water_conv": 1,
        "pulse_conv": 1,
        "water": 1,
    }
    assert outputs["reset_status"] == {
        "reset_event": "reset",
        "device_status": "on",
    }
