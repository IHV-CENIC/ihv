"""Define the approved quality flags shared by public producers and readers."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypedDict

from sensors.influxdb.matric_response import has_early_cc_pair_shape

if TYPE_CHECKING:
    from sensors.influxdb.matric_response import MatricReading


class PublicReadingQuality(TypedDict):
    """Bounded packet provenance, without raw fields or calibration claims."""

    response_format: str | None
    checksum_status: str | None
    potential_quality: str | None
    temperature_quality: str | None


QUALITY_VALUES = {
    "response_format": frozenset(
        {
            "original_pair",
            "historical_v_terminated_pair",
            "meter_partial_frame",
            "meter_complete_frame",
        }
    ),
    "checksum_status": frozenset(
        {"not_present", "unavailable", "legacy_verified_crc_unavailable", "verified"}
    ),
    "potential_quality": frozenset(
        {"unknown_first_field_units", "reported_kpa_calibration_not_validated"}
    ),
    "temperature_quality": frozenset(
        {
            "numeric_field_complete",
            "numeric_prefix_fraction_missing",
            "one_digit_prefix_unrecoverable",
            "unknown_unit_and_incomplete_response",
        }
    ),
}


def matric_reading_quality(
    raw: str, reading: MatricReading, device_name: str | None
) -> PublicReadingQuality:
    """Preserve Cc unit uncertainty and literal temperature completeness.

    A missing source identity keeps the same early response shape conservative.
    Other known sensors retain their reported potential. No conversion or
    temperature estimate is inferred from an incomplete numeric field.
    """
    uncertain = device_name in {None, "SDI-12-LS-US915-2"} and has_early_cc_pair_shape(raw)
    token = reading.temperature_text
    if re.fullmatch(r"[+-]?\d", token):
        temperature = "one_digit_prefix_unrecoverable"
    elif uncertain:
        temperature = "unknown_unit_and_incomplete_response"
    elif token.endswith(".") or "." not in token:
        temperature = "numeric_prefix_fraction_missing"
    else:
        temperature = "numeric_field_complete"
    return {
        "response_format": reading.response_format,
        "checksum_status": reading.checksum_status,
        "potential_quality": (
            "unknown_first_field_units"
            if uncertain
            else "reported_kpa_calibration_not_validated"
        ),
        "temperature_quality": temperature,
    }
