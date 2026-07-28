"""Audit and retire obsolete ATMOS 41 ThingsBoard calculated-field decoders.

The current rule-chain normalizer owns complete Gen2 telemetry decoding. This module owns only
the predecessor field definitions and their guarded API deletion path, which the normalizer CLI
uses after taking a caller-requested snapshot.
"""

from __future__ import annotations

from typing import Any

from dashboard.thingsboard.thingsboard_api import ThingsBoardSession, session_request


ATMOS41_DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"

LEGACY_CALCULATED_FIELD_CONFIGURATIONS = {
    "solar": {
        "type": "SCRIPT",
        "arguments": {
            "solar": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = solar;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            '    "Solar": parts[1]\n'
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
    "windSpeed": {
        "type": "SCRIPT",
        "arguments": {
            "windSpeed": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = windSpeed;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            "    windSpeed: parts[5]\n"
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
    "windDirection": {
        "type": "SCRIPT",
        "arguments": {
            "windDirection": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = windDirection;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            "    windDirection: parts[6]\n"
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
    "airTemperature": {
        "type": "SCRIPT",
        "arguments": {
            "airTemperature": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = airTemperature;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            "    airTemperature: parts[8]\n"
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
}


def fetch_atmos41_calculated_fields(session: ThingsBoardSession) -> list[dict[str, Any]]:
    """Fetch every calculated field currently scoped to the ATMOS 41 device.

    Args:
        session: Authenticated ThingsBoard session used for the tenant API request.

    Returns:
        Object-shaped calculated-field records from the complete first API page.

    Raises:
        ValueError: If ThingsBoard returns an invalid or unexpectedly paginated response.
    """

    page = session_request(
        session,
        path=(
            f"/api/DEVICE/{ATMOS41_DEVICE_ID}/calculatedFields"
            "?pageSize=100&page=0&sortProperty=name&sortOrder=ASC"
        ),
        method="GET",
    )
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise ValueError("ThingsBoard did not return the ATMOS calculated-field list")
    if page.get("hasNext") is True:
        raise ValueError("ATMOS calculated-field page is unexpectedly incomplete")
    return [field for field in page["data"] if isinstance(field, dict)]


def legacy_atmos41_calculated_fields(
    fields: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Select exact legacy decoders and retain same-named customized fields.

    Args:
        fields: Current calculated-field records returned by ThingsBoard.

    Returns:
        Exact duplicate definitions eligible for deletion and sorted customized field names
        that must block retirement.
    """

    duplicate_decoders: list[dict[str, Any]] = []
    unrecognized_names: list[str] = []
    for field in fields:
        name = field.get("name")
        if name not in LEGACY_CALCULATED_FIELD_CONFIGURATIONS:
            continue
        if field.get("configuration") == LEGACY_CALCULATED_FIELD_CONFIGURATIONS[name]:
            duplicate_decoders.append(field)
        else:
            unrecognized_names.append(str(name))
    return duplicate_decoders, sorted(unrecognized_names)


def retire_legacy_atmos41_calculated_fields(
    session: ThingsBoardSession,
    *,
    fields: list[dict[str, Any]],
) -> list[str]:
    """Delete only exact legacy decoder definitions without changing telemetry history.

    Args:
        session: Authenticated ThingsBoard session used for delete requests.
        fields: Current calculated-field records evaluated by the exact-definition audit.

    Returns:
        Calculated-field IDs deleted once each, in the tenant list's stable order.

    Raises:
        ValueError: If a same-named custom field or a missing field ID makes deletion unsafe.
    """

    duplicate_decoders, unrecognized_names = legacy_atmos41_calculated_fields(fields)
    if unrecognized_names:
        raise ValueError(
            "Refusing to delete same-named ATMOS calculated fields with unexpected "
            f"definitions: {', '.join(unrecognized_names)}"
        )
    retired_ids: list[str] = []
    for field in duplicate_decoders:
        field_id = field.get("id", {}).get("id")
        if not isinstance(field_id, str) or not field_id:
            raise ValueError(f"Legacy ATMOS calculated field {field.get('name')!r} has no ID")
        session_request(
            session,
            path=f"/api/calculatedField/{field_id}",
            method="DELETE",
        )
        retired_ids.append(field_id)
    return retired_ids


__all__ = [
    "LEGACY_CALCULATED_FIELD_CONFIGURATIONS",
    "fetch_atmos41_calculated_fields",
    "legacy_atmos41_calculated_fields",
    "retire_legacy_atmos41_calculated_fields",
]
