"""Match sensor-sheet rows against normalized inventory records."""

from __future__ import annotations

from collections import Counter

from GIS.scripts.enrich_sensor_sheet_inventory import family_key, inventory_base_name
from GIS.scripts.text_normalization import normalize_eui_hint, normalize_text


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
        normalize_text(row.get("IDB Device Name")),
        inventory_base_name(row.get("IDB Device Name")),
        normalize_text(row.get("Device Name")),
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

    device_name = normalize_text(row.get("Device Name"))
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

    current_eui = normalize_text(row.get("euid")).lower()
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


def apply_inventory_record(row: dict[str, str], record: dict[str, str]) -> dict[str, str]:
    """Overlay inventory evidence without replacing a deployed EUI/name pairing."""

    updated = dict(row)
    current_eui = normalize_text(updated.get("euid")).lower()
    current_inventory_name = normalize_text(updated.get("IDB Device Name"))
    if not (current_eui == record["dev_eui"] and current_inventory_name):
        updated["IDB Device Name"] = record["inventory_name"]
    updated["euid"] = record["dev_eui"]

    if "###" in normalize_text(updated.get("Device Name")):
        updated["Match with EUI"] = record["dev_eui"][-5:]

    description = normalize_text(updated.get("Description"))
    if (not description or "###" in normalize_text(updated.get("Device Name"))) and record[
        "description"
    ]:
        updated["Description"] = record["description"]
    return updated


def build_missing_inventory_row(
    *,
    fieldnames: list[str],
    record: dict[str, str],
) -> dict[str, str]:
    """Build a synthetic row for an inventory device missing from the GIS sheet."""

    row = {field: "" for field in fieldnames}
    row["Device Name"] = record["inventory_name"]
    row["Description"] = record["description"]
    row["IDB Device Name"] = record["inventory_name"]
    row["euid"] = record["dev_eui"]
    return row


def merge_rows_with_inventory(
    *,
    rows: list[dict[str, str]],
    fieldnames: list[str],
    inventory_records: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Merge live sheet rows with the workbook inventory and append unmatched devices."""

    all_by_eui = inventory_record_by_eui(inventory_records)
    unique_name_records = unique_inventory_name_map(inventory_records)
    remaining_by_eui = dict(all_by_eui)

    merged_rows: list[dict[str, str]] = []
    for row in rows:
        record = match_inventory_record(
            row,
            all_by_eui=all_by_eui,
            unique_name_records=unique_name_records,
            remaining_by_eui=remaining_by_eui,
        )
        if record is not None:
            row = apply_inventory_record(row, record)
            remaining_by_eui.pop(record["dev_eui"], None)
        merged_rows.append(row)

    for record in inventory_records:
        if record["dev_eui"] in remaining_by_eui:
            merged_rows.append(
                build_missing_inventory_row(fieldnames=fieldnames, record=record)
            )
    return merged_rows


__all__ = [
    "apply_inventory_record",
    "build_missing_inventory_row",
    "inventory_name_candidates",
    "inventory_record_by_eui",
    "match_inventory_record",
    "match_inventory_record_by_eui_hint",
    "match_inventory_record_by_placeholder_family",
    "merge_rows_with_inventory",
    "unique_inventory_match",
    "unique_inventory_name_map",
]
