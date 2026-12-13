"""Define the guarded Milesight profile contracts and load their pinned decoders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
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


def load_pinned_decoder(
    contract: MilesightProfileContract,
    path: Path | None = None,
) -> str:
    """Load a reviewed decoder only when its content hash matches the contract.

    Args:
        contract: Device profile and pinned decoder identity.
        path: Optional alternate path used to validate a candidate decoder.

    Returns:
        The verified JavaScript source.

    Raises:
        OSError: If the selected decoder path cannot be read.
        ValueError: If the decoder content does not match the reviewed digest.
    """

    selected_path = contract.decoder_path if path is None else path
    script = selected_path.read_text(encoding="utf-8")
    digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
    if digest != contract.decoder_sha256:
        raise ValueError(f"Unexpected {contract.device_label} decoder SHA-256: {digest}")
    return script


__all__ = ["DecoderValidator", "MilesightProfileContract", "load_pinned_decoder"]
