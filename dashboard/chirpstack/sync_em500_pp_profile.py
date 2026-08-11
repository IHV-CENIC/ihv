#!/usr/bin/env python3
"""Validate the EM500-PP decoder and invoke shared guarded profile synchronization."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import dashboard.chirpstack.milesight_profile_contracts as _profile_contracts
import dashboard.chirpstack.milesight_profile_decoder as _profile_decoder
from dashboard.chirpstack.milesight_profile_sync import run_profile_sync_cli


PROFILE_CONTRACT = _profile_contracts.MilesightProfileContract(
    device_label="EM500-PP",
    operation="synchronize-em500-pp-profile",
    application_name="EM500-PP-4842",
    device_name="EM500-PP-4842",
    dev_eui="24e124126e471477",
    profile_name="EM500-PP-4842 - Pipe Pressure Sensor",
    uplink_interval_seconds=600,
    decoder_commit="e79c9d8b25ec66b6aad34c9240cfaa2ccd1353e3",
    decoder_sha256="1a0c0cd8bd319bd88af20ab7af7dff7bfdd3fb9a85ef4aabee2e53513b1a32a8",
    decoder_path=Path(__file__).parent / "codecs" / "em500_pp_decoder.js",
)
SAMPLE_PAYLOADS = {
    "milesight_readme": bytes.fromhex("017564037b0a00"),
    "current_pressure": bytes.fromhex("037bd800"),
    "history": bytes.fromhex("20ce0d755b630a00"),
    "metadata": bytes.fromhex("ff0110ff090310ff0a0301ff0f00"),
    "reset_status": bytes.fromhex("fffe01ff0b01"),
}


def validate_decoder(script: str) -> dict[str, dict[str, Any]]:
    """Validate official, live, history, metadata, and status payload contracts.

    Args:
        script: Reviewed JavaScript decoder source to exercise.

    Returns:
        Decoded data keyed by stable sample name.

    Raises:
        ValueError: If any sample differs from the reviewed EM500-PP contract.
    """

    outputs = {
        label: _profile_decoder.execute_decoder(
            script,
            payload,
            device_label=PROFILE_CONTRACT.device_label,
        )["data"]
        for label, payload in SAMPLE_PAYLOADS.items()
    }
    if outputs["milesight_readme"] != {"battery": 100, "pressure": 10}:
        raise ValueError("Milesight README sample did not decode exactly")
    if outputs["current_pressure"] != {"pressure": 216}:
        raise ValueError("EM500-PP live pressure payload did not decode exactly")
    if outputs["history"] != {"history": [{"timestamp": 1666938125, "pressure": 10}]}:
        raise ValueError("EM500-PP historical sample did not decode exactly")
    if outputs["metadata"] != {
        "ipso_version": "v1.0",
        "hardware_version": "v3.1",
        "firmware_version": "v3.1",
        "lorawan_class": "Class A",
    }:
        raise ValueError("EM500-PP metadata sample did not decode exactly")
    if outputs["reset_status"] != {
        "reset_event": "reset",
        "device_status": "on",
    }:
        raise ValueError("EM500-PP reboot/status payload did not decode exactly")
    return outputs


def main() -> int:
    """Run the EM500-PP command through the shared synchronization transaction."""

    return run_profile_sync_cli(PROFILE_CONTRACT, validate_decoder)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["PROFILE_CONTRACT", "SAMPLE_PAYLOADS", "main", "validate_decoder"]
