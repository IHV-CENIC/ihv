"""Match sensor-sheet rows against normalized inventory records."""

from __future__ import annotations

from collections import Counter

from GIS.scripts.enrich_sensor_sheet_inventory import family_key, inventory_base_name
from GIS.scripts.text_normalization import normalize_eui_hint
from scripts.text_values import collapsed_text as _collapsed_text


def unique_inventory_name_map(records: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Map unique inventory/base names to their corresponding device record."""

    counts = Counter(
        key
        for record in records
        for key in {record["inventory_name"], record["base_name"]}
        if key
    )
    unique: dict[str, dict[str, str]] = {}
    for record in records:
        for key in (record["inventory_name"], record["base_name"]):
            if key and counts[key] == 1:
                unique[key] = record
    return unique


def inventory_record_by_eui(records: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Index inventory records by their normalized dev-eui value."""

    return {record["dev_eui"]: record for record in records}


def inventory_name_candidates(row: dict[str, str]) -> tuple[str, ...]:
    """Return normalized row names used for unique inventory-name matching.

    Args:
        row: Sensor-sheet row that may contain GIS and inventory device names.

    Returns:
        Non-empty name candidates in the matching order used by the inventory resolver.
    """

    candidates = (
        _collapsed_text(row.get("IDB Device Name")),
        inventory_base_name(row.get("IDB Device Name")),
        _collapsed_text(row.get("Device Name")),
        inventory_base_name(row.get("Device Name")),
    )
    return tuple(candidate for candidate in candidates if candidate)


def unique_inventory_match(records: list[dict[str, str]]) -> dict[str, str] | None:
    """Return the only matching inventory record when a fallback is unambiguous.

    Args:
        records: Candidate inventory records from one fallback matching rule.

    Returns:
        The single candidate record, or ``None`` when the rule matched none or many.
    """

    if len(records) == 1:
        return records[0]
    return None


def match_inventory_record_by_eui_hint(
    row: dict[str, str],
    remaining_by_eui: dict[str, dict[str, str]],
) -> dict[str, str] | None:
    """Match one row by its normalized EUI suffix hint.

    Args:
        row: Sensor-sheet row that may contain a ``Match with EUI`` suffix hint.
        remaining_by_eui: Unmatched inventory records keyed by normalized dev-eui.

    Returns:
        The unique remaining record whose dev-eui ends with the hint, if any.
    """

    eui_hint = normalize_eui_hint(row.get("Match with EUI"))
    if not eui_hint:
        return None
    return unique_inventory_match(
        [
            record
            for record in remaining_by_eui.values()
            if record["dev_eui"].endswith(eui_hint)
        ]
    )


def match_inventory_record_by_placeholder_family(
    row: dict[str, str],
    remaining_by_eui: dict[str, dict[str, str]],
) -> dict[str, str] | None:
    """Match placeholder GIS device names by a unique remaining inventory family.

    Args:
        row: Sensor-sheet row that may use ``###`` as an unresolved device suffix.
        remaining_by_eui: Unmatched inventory records keyed by normalized dev-eui.

    Returns:
        The unique remaining record with the row's family key, if the row is a
        placeholder device name.
    """

    device_name = _collapsed_text(row.get("Device Name"))
    if "###" not in device_name:
        return None
    family = family_key(device_name)
    return unique_inventory_match(
        [record for record in remaining_by_eui.values() if record["family_key"] == family]
    )


def match_inventory_record(
    row: dict[str, str],
    *,
    all_by_eui: dict[str, dict[str, str]],
    unique_name_records: dict[str, dict[str, str]],
    remaining_by_eui: dict[str, dict[str, str]],
) -> dict[str, str] | None:
    """Match one sheet row to the best remaining inventory record.

    Args:
        row: Sensor-sheet row to resolve against inventory records.
        all_by_eui: All inventory records keyed by normalized dev-eui.
        unique_name_records: Inventory records keyed by names that are unique across the
            workbook.
        remaining_by_eui: Unmatched inventory records keyed by normalized dev-eui.

    Returns:
        The selected inventory record, or ``None`` when the row cannot be matched.
    """

    current_eui = _collapsed_text(row.get("euid")).lower()
    if current_eui and current_eui in remaining_by_eui:
        return remaining_by_eui[current_eui]

    record = match_inventory_record_by_eui_hint(row, remaining_by_eui)
    if record is not None:
        return record

    for candidate in inventory_name_candidates(row):
        record = unique_name_records.get(candidate)
        if record is not None and record["dev_eui"] in remaining_by_eui:
            return record

    record = match_inventory_record_by_placeholder_family(row, remaining_by_eui)
    if record is not None:
        return record

    if current_eui:
        return all_by_eui.get(current_eui)
    return None


__all__ = [
    "inventory_name_candidates",
    "inventory_record_by_eui",
    "match_inventory_record",
    "match_inventory_record_by_eui_hint",
    "match_inventory_record_by_placeholder_family",
    "unique_inventory_match",
    "unique_inventory_name_map",
]
