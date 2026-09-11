"""Resolve the exact live temperature sources used by block GDD calculations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sensors.thingsboard.thingsboard_metric_entries import device_entries
from sensors.dashboard.thingsboard.thingsboard_soil_dashboard_helpers import (
    widget_group_for_block,
)


BLOCK_ORDER = ("B North", "F", "Ca-Cc", "P")
CO2_TEMPERATURE_KEY = "data_temperature"
SINGLE_SOIL_TEMPERATURE_KEY = "data_temp_SOIL"
QUAD_SOIL_TEMPERATURE_KEYS = tuple(f"data_temp_SOIL{index}" for index in range(1, 5))


@dataclass(frozen=True)
class TemperatureDevice:
    """One ThingsBoard device and the temperature keys consumed from it."""

    device_id: str
    device_name: str
    keys: tuple[str, ...]


@dataclass(frozen=True)
class BlockGddSources:
    """Upslope and downslope air and soil sources for a vineyard block group."""

    block: str
    upslope: TemperatureDevice
    downslope: TemperatureDevice
    upslope_soil: TemperatureDevice
    downslope_soil: TemperatureDevice


def _require_one_device(
    devices: list[TemperatureDevice],
    *,
    block: str,
    role: str,
) -> TemperatureDevice:
    """Return one exact source while rejecting silent omissions or duplicates."""

    if len(devices) != 1:
        names = sorted(device.device_name for device in devices)
        raise ValueError(
            f"Block {block} requires exactly one {role} source; found {names or 'none'}"
        )
    return devices[0]


def resolve_block_gdd_sources(
    telemetry_inventory: dict[str, Any],
    mapping: dict[str, Any],
) -> tuple[BlockGddSources, ...]:
    """Resolve and validate the current four block-level GDD source triples.

    Args:
        telemetry_inventory: Tracked ThingsBoard device and telemetry-key inventory.
        mapping: Canonical GIS-backed device block and slope mapping.

    Returns:
        Four source groups in stable dashboard order.

    Raises:
        ValueError: If a block lacks one CO2 and one soil-temperature device at each slope,
            or if an unexpected block appears.
    """

    co2_by_block_and_slope: dict[tuple[str, str], list[TemperatureDevice]] = {}
    soil_by_block_and_slope: dict[tuple[str, str], list[TemperatureDevice]] = {}
    for entry in device_entries(telemetry_inventory, mapping):
        block = widget_group_for_block(entry.block)
        if (
            entry.device_name.startswith("EM500-CO2-915M-")
            and CO2_TEMPERATURE_KEY in entry.key_names
        ):
            co2_by_block_and_slope.setdefault((block, entry.slope), []).append(
                TemperatureDevice(
                    device_id=entry.device_id,
                    device_name=entry.device_name,
                    keys=(CO2_TEMPERATURE_KEY,),
                )
            )
        soil_keys: tuple[str, ...] | None = None
        if entry.device_name.startswith("SE0X-LS-") and set(
            QUAD_SOIL_TEMPERATURE_KEYS
        ).issubset(entry.key_names):
            soil_keys = QUAD_SOIL_TEMPERATURE_KEYS
        elif (
            entry.device_name.startswith("SE01-LS-")
            and SINGLE_SOIL_TEMPERATURE_KEY in entry.key_names
        ):
            soil_keys = (SINGLE_SOIL_TEMPERATURE_KEY,)
        if soil_keys is not None:
            soil_by_block_and_slope.setdefault((block, entry.slope), []).append(
                TemperatureDevice(
                    device_id=entry.device_id,
                    device_name=entry.device_name,
                    keys=soil_keys,
                )
            )

    discovered_blocks = {block for block, _slope in co2_by_block_and_slope} | {
        block for block, _slope in soil_by_block_and_slope
    }
    expected_blocks = set(BLOCK_ORDER)
    if discovered_blocks != expected_blocks:
        raise ValueError(
            "Block GDD sources changed; expected "
            f"{sorted(expected_blocks)}, found {sorted(discovered_blocks)}"
        )

    return tuple(
        BlockGddSources(
            block=block,
            upslope=_require_one_device(
                co2_by_block_and_slope.get((block, "upslope"), []),
                block=block,
                role="upslope CO2 temperature",
            ),
            downslope=_require_one_device(
                co2_by_block_and_slope.get((block, "downslope"), []),
                block=block,
                role="downslope CO2 temperature",
            ),
            upslope_soil=_require_one_device(
                soil_by_block_and_slope.get((block, "upslope"), []),
                block=block,
                role="upslope soil temperature",
            ),
            downslope_soil=_require_one_device(
                soil_by_block_and_slope.get((block, "downslope"), []),
                block=block,
                role="downslope soil temperature",
            ),
        )
        for block in BLOCK_ORDER
    )


__all__ = [
    "BLOCK_ORDER",
    "CO2_TEMPERATURE_KEY",
    "QUAD_SOIL_TEMPERATURE_KEYS",
    "SINGLE_SOIL_TEMPERATURE_KEY",
    "BlockGddSources",
    "TemperatureDevice",
    "resolve_block_gdd_sources",
]
