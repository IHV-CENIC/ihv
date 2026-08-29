"""Define the managed Milesight fleet and device reliability commands.

This pure owner keeps device identity and documented feature command/reply bytes available to
read-only audits and guarded mutation workflows without importing ChirpStack transport or
concurrency machinery.
"""

from __future__ import annotations

from dataclasses import dataclass

from dashboard.chirpstack.history_recovery import DownlinkQuery


@dataclass(frozen=True)
class MilesightTarget:
    """Identify one managed Milesight device and its history payload family.

    Attributes:
        name: Exact ChirpStack device display name.
        dev_eui: Canonical hexadecimal DevEUI.
        family: History-decoder family used by reconciliation reports.
    """

    name: str
    dev_eui: str
    family: str


TARGETS = (
    MilesightTarget("EM500-CO2-915M-1", "24e124126f015410", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-2", "24e124126f015418", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-3", "24e124126f211868", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-4", "24e124126f218775", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-5", "24e124126f426180", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-6", "24e124126f427032", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-7", "24e124126f427423", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-8", "24e124126f427446", "em500-co2"),
    MilesightTarget("EM500-PP-4842", "24e124126e471477", "em500-pp"),
)
EM500_CO2_TARGETS = tuple(target for target in TARGETS if target.family == "em500-co2")
FEATURE_COMMANDS = {
    "data-storage": bytes.fromhex("ff6801"),
    "data-retransmission": bytes.fromhex("ff6901"),
    "rejoin-mode": bytes.fromhex("7e05090050da01017e"),
}
FEATURE_RESPONSES = {
    "data-storage": bytes.fromhex("fe6801"),
    "data-retransmission": bytes.fromhex("fe6901"),
    "rejoin-mode": bytes.fromhex("7e850600007e"),
}


def milesight_feature_downlink(feature: str) -> DownlinkQuery:
    """Build one documented Milesight enable command for default FPort 85.

    Args:
        feature: Supported reliability feature name.

    Returns:
        Confirmable downlink payload with no history-record expectation.

    Raises:
        ValueError: If the feature is not in the documented command allowlist.
    """

    try:
        payload = FEATURE_COMMANDS[feature]
    except KeyError as error:
        raise ValueError(f"Unsupported Milesight reliability feature: {feature}") from error
    return DownlinkQuery(f_port=85, payload=payload, maximum_records=0)


__all__ = [
    "EM500_CO2_TARGETS",
    "FEATURE_COMMANDS",
    "FEATURE_RESPONSES",
    "TARGETS",
    "MilesightTarget",
    "milesight_feature_downlink",
]
