"""Normalize sensor inventory names, family keys, and default descriptions.

Workbook loading, row matching, reference lookup, and block inference use these shared rules
without depending on XLSX parsing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from scripts.text_values import collapsed_text as _collapsed_text


INVENTORY_SUFFIX_RE = re.compile(r"\s+\([^)]*\)$")
FAMILY_SUFFIX_RE = re.compile(r"^(.*?)-(?:[0-9]+|[A-Fa-f0-9]{5}|#+)$")


@dataclass(frozen=True)
class DeviceDescriptionRule:
    """Prefix rule for a default sensor inventory description.

    Attributes:
        prefix: Device-name prefix that identifies the sensor family.
        description: Description text written into enriched sensor rows.
        match_base_name: Whether to match the stripped inventory base name instead of the
            normalized full inventory name.
    """

    prefix: str
    description: str
    match_base_name: bool = True

    def matches(self, *, name: str, base_name: str) -> bool:
        """Return whether this rule applies to a normalized inventory name.

        Args:
            name: Normalized full inventory name.
            base_name: Inventory name after dropping parenthetical suffixes.

        Returns:
            ``True`` when this rule's prefix matches the configured name field.
        """
        target_name = base_name if self.match_base_name else name
        return target_name.startswith(self.prefix)


SDI12_ATMOS_DESCRIPTION = (
    "LoRaWAN SDI-12 interface node for ATMOS 41 weather station (US915 band)."
)
SDI12_MATRIC_DESCRIPTION = "LoRaWAN SDI-12 interface node for soil matric sensor (US915 band)."
DEVICE_DESCRIPTION_RULES = (
    DeviceDescriptionRule(
        prefix="EM500-CO2-915M",
        description=(
            "LoRaWAN CO₂, temperature, and humidity sensor (Milesight EM500 series, 915 MHz)."
        ),
    ),
    DeviceDescriptionRule(
        prefix="EM500-PP",
        description=(
            "Milesight EM500 pulse-count interface for external sensors/meters (LoRaWAN)."
        ),
    ),
    DeviceDescriptionRule(
        prefix="SE01-LS",
        description=(
            "LoRaWAN soil/environment sensor node (SenseEdge series) "
            "for field environmental monitoring."
        ),
    ),
    DeviceDescriptionRule(
        prefix="SE0X-LS",
        description="LoRaWAN SenseEdge environmental sensor node - Quad Version",
    ),
    DeviceDescriptionRule(
        prefix="SenseCAP S2103 CO2",
        description=(
            "SenseCAP S2103 LoRaWAN CO₂, temperature, and humidity environmental sensor."
        ),
        match_base_name=False,
    ),
    DeviceDescriptionRule(
        prefix="EM300-DI",
        description="Milesight EM300-DI dry-contact / pulse-counter sensor (LoRaWAN).",
        match_base_name=False,
    ),
    DeviceDescriptionRule(
        prefix="RAK12027",
        description="RAK12027 WisBlock seismic / earthquake sensor (LoRaWAN).",
        match_base_name=False,
    ),
)


def inventory_base_name(value: Any) -> str:
    """Strip trailing parenthetical suffixes from an inventory device name."""
    return INVENTORY_SUFFIX_RE.sub("", _collapsed_text(value))


def family_key(value: Any) -> str:
    """Reduce an inventory name to the family key used for fuzzy matching."""
    normalized = inventory_base_name(value)
    match = FAMILY_SUFFIX_RE.match(normalized)
    if match is not None:
        return match.group(1)
    return normalized


def default_description(inventory_name: str) -> str:
    """Return the default description text for a recognized inventory device name.

    Args:
        inventory_name: Raw device name from the inventory workbook.

    Returns:
        Description text for known LoRaWAN sensor families, or an empty string for
        unrecognized devices.
    """
    name = _collapsed_text(inventory_name)
    upper_name = name.upper()
    base_name = inventory_base_name(name)
    if base_name.startswith("SDI-12-LS-US915"):
        if "ATMOS 41" in upper_name:
            return SDI12_ATMOS_DESCRIPTION
        return SDI12_MATRIC_DESCRIPTION
    for rule in DEVICE_DESCRIPTION_RULES:
        if rule.matches(name=name, base_name=base_name):
            return rule.description
    return ""


__all__ = ["default_description", "family_key", "inventory_base_name"]
