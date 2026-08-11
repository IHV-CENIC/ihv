#!/usr/bin/env python3
"""Validate the EM300-DI decoder and invoke shared guarded profile synchronization."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dashboard.chirpstack.em300_di_audit_contract import DEVICE_NAME, DEV_EUI
import dashboard.chirpstack.milesight_profile_contracts as _profile_contracts
import dashboard.chirpstack.milesight_profile_decoder as _profile_decoder
from dashboard.chirpstack.milesight_profile_sync import run_profile_sync_cli


PROFILE_CONTRACT = _profile_contracts.MilesightProfileContract(
    device_label="EM300-DI",
    operation="synchronize-em300-di-profile",
    application_name="EM300-DI",
    device_name=DEVICE_NAME,
    dev_eui=DEV_EUI,
    profile_name="EM300-DI",
    uplink_interval_seconds=600,
    decoder_commit="e79c9d8b25ec66b6aad34c9240cfaa2ccd1353e3",
    decoder_sha256="f1710511229c23983f08b4b99e403496172fdd84d01ec7d1a7e550e4488d5d14",
    decoder_path=Path(__file__).parent / "codecs" / "em300_di_decoder.js",
)
SAMPLE_PAYLOADS = {
    "milesight_readme": bytes.fromhex("01755c0367340104686520ce9e74466310015d020000010000"),
    "current_conversion": bytes.fromhex("01754c0367cf0004686005e10a000a000000803f"),
    "reset_status": bytes.fromhex("fffe01ff0b01"),
}


def validate_decoder(script: str) -> dict[str, dict[str, Any]]:
    """Validate official, conversion-mode, history, and reboot payload contracts.

    Args:
        script: Reviewed JavaScript decoder source to exercise.

    Returns:
        Decoded data keyed by stable sample name.

    Raises:
        ValueError: If any sample differs from the reviewed EM300-DI contract.
    """

    outputs = {
        label: _profile_decoder.execute_decoder(
            script,
            payload,
            device_label=PROFILE_CONTRACT.device_label,
        )["data"]
        for label, payload in SAMPLE_PAYLOADS.items()
    }
    readme = outputs["milesight_readme"]
    if (
        readme.get("battery") != 92
        or readme.get("temperature") != 30.8
        or readme.get("humidity") != 50.5
    ):
        raise ValueError("Milesight README sample did not decode exactly")
    expected_history = {
        "timestamp": 1665561758,
        "temperature": 27.2,
        "humidity": 46.5,
        "gpio_type": "counter",
        "pulse": 256,
    }
    if readme.get("history") != [expected_history]:
        raise ValueError("Milesight historical sample did not decode exactly")
    if outputs["current_conversion"] != {
        "battery": 76,
        "temperature": 20.7,
        "humidity": 48,
        "water_conv": 1,
        "pulse_conv": 1,
        "water": 1,
    }:
        raise ValueError("EM300-DI conversion payload did not decode exactly")
    if outputs["reset_status"] != {
        "reset_event": "reset",
        "device_status": "on",
    }:
        raise ValueError("EM300-DI reboot/status payload did not decode exactly")
    return outputs


def main() -> int:
    """Run the EM300-DI command through the shared synchronization transaction."""

    return run_profile_sync_cli(PROFILE_CONTRACT, validate_decoder)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["PROFILE_CONTRACT", "SAMPLE_PAYLOADS", "main", "validate_decoder"]
