"""Define stable contracts for guarded Milesight profile synchronization."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DecoderValidator = Callable[[str], dict[str, dict[str, Any]]]


@dataclass(frozen=True)
class MilesightProfileContract:
    """Describe one isolated device profile and its pinned decoder.

    Attributes:
        device_label: Stable operator-facing device family label used in errors.
        operation: Report operation identifier retained across dry runs and applies.
        application_name: Exact application expected to own the target device.
        device_name: Exact ChirpStack device name expected on the profile.
        dev_eui: Canonical device EUI used for queue checks and assignment guards.
        profile_name: Exact profile name to discover within the configured tenant.
        uplink_interval_seconds: Canonical declared device cadence.
        decoder_commit: Reviewed upstream SensorDecoders commit.
        decoder_sha256: Expected SHA-256 digest of the repository decoder copy.
        decoder_path: Repository path to the pinned JavaScript decoder.
    """

    device_label: str
    operation: str
    application_name: str
    device_name: str
    dev_eui: str
    profile_name: str
    uplink_interval_seconds: int
    decoder_commit: str
    decoder_sha256: str
    decoder_path: Path

    def expected_assignment(self) -> list[dict[str, str]]:
        """Return the sole device assignment permitted for a live mutation."""

        return [
            {
                "application_name": self.application_name,
                "device_name": self.device_name,
                "dev_eui": self.dev_eui,
            }
        ]


__all__ = ["DecoderValidator", "MilesightProfileContract"]
