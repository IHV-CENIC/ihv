"""Merge sensor-sheet rows with directly matched inventory evidence."""

from __future__ import annotations

from GIS.scripts import enrich_sensor_sheet_inventory_matching as _matching_owner
from scripts.text_values import collapsed_text as _collapsed_text


def apply_inventory_record(row: dict[str, str], record: dict[str, str]) -> dict[str, str]:
    """Overlay inventory evidence without replacing a deployed EUI/name pairing.

    Placeholder device names receive the inventory EUI suffix and any available inventory
    description. Other names retain a non-empty existing description.

    Args:
        row: Existing sensor-sheet row.
        record: Normalized inventory record selected by the matching owner.

    Returns:
        Updated copy of the sensor-sheet row.
    """
    updated = dict(row)
    current_eui = _collapsed_text(updated.get("euid")).lower()
    current_inventory_name = _collapsed_text(updated.get("IDB Device Name"))
    if not (current_eui == record["dev_eui"] and current_inventory_name):
        updated["IDB Device Name"] = record["inventory_name"]
    updated["euid"] = record["dev_eui"]

    is_placeholder = "###" in _collapsed_text(updated.get("Device Name"))
    if is_placeholder:
        updated["Match with EUI"] = record["dev_eui"][-5:]

    description = _collapsed_text(updated.get("Description"))
    if (not description or is_placeholder) and record["description"]:
        updated["Description"] = record["description"]
    return updated


def build_missing_inventory_row(
    *,
    fieldnames: list[str],
    record: dict[str, str],
) -> dict[str, str]:
    """Build a synthetic row for an inventory device missing from the GIS sheet.

    Args:
        fieldnames: Output sheet columns.
        record: Unmatched normalized inventory record.

    Returns:
        Blank output row populated with the inventory identity and description.
    """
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
    """Merge live sheet rows with the workbook inventory and append unmatched devices.

    Args:
        rows: Existing sensor-sheet rows in source order.
        fieldnames: Output sheet columns.
        inventory_records: Normalized inventory rows in workbook order.

    Returns:
        Existing rows with matched evidence followed by unmatched inventory rows.
    """
    all_by_eui = _matching_owner.inventory_record_by_eui(inventory_records)
    unique_name_records = _matching_owner.unique_inventory_name_map(inventory_records)
    remaining_by_eui = dict(all_by_eui)

    merged_rows: list[dict[str, str]] = []
    for row in rows:
        record = _matching_owner.match_inventory_record(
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
    "merge_rows_with_inventory",
]
