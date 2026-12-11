"""Load workbook inventory and merge complete sensor-sheet rows.

Own inventory filtering, ordered identity matching, deployed-name preservation,
overlays and missing-device rows. Shared XLSX decoding, naming and ignored-device
policy retain independent owners."""

from __future__ import annotations
import zipfile
from pathlib import Path
from GIS.scripts import sensor_inventory_names as inventory_names
from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity
from GIS.scripts.xlsx_workbook import iter_xlsx_rows, xlsx_shared_strings, xlsx_sheet_targets
from common.values.text_values import collapsed_text as _collapsed_text
from collections import Counter
from GIS.scripts.sensor_inventory_names import family_key, inventory_base_name
from GIS.scripts.text_normalization import normalize_eui_hint


def _build_inventory_record(
    *,
    brand: str,
    inventory_name: str,
    serial_number: str,
    dev_eui: str,
) -> dict[str, str]:
    """Build the normalized inventory record used by sheet enrichment.

    Args:
        brand: Normalized device brand from the workbook.
        inventory_name: Normalized workbook device name.
        serial_number: Normalized device serial number.
        dev_eui: Normalized lowercase device EUI.

    Returns:
        Inventory record with derived base-name, default description, and family key.
    """
    return {
        "brand": brand,
        "inventory_name": inventory_name,
        "base_name": inventory_names.inventory_base_name(inventory_name),
        "serial_number": serial_number,
        "dev_eui": dev_eui,
        "description": inventory_names.default_description(inventory_name),
        "family_key": inventory_names.family_key(inventory_name),
    }


def load_inventory_records(path: Path) -> list[dict[str, str]]:
    """Load unique operational inventory records from the workbook Devices sheet.

    Args:
        path: Source XLSX inventory workbook.

    Returns:
        Normalized device records in workbook order, with duplicate EUIs and ignored
        identities omitted.

    Raises:
        OSError: If the workbook cannot be read.
        zipfile.BadZipFile: If the workbook is not a readable ZIP archive.
        ValueError: If the Devices sheet is absent.
        xml.etree.ElementTree.ParseError: If workbook XML is malformed.
    """
    with zipfile.ZipFile(path) as archive:
        shared_strings = xlsx_shared_strings(archive)
        targets = xlsx_sheet_targets(archive)
        sheet_path = targets.get("Devices")
        if not sheet_path:
            raise ValueError(f"Workbook {path} is missing a Devices sheet")

        seen_euis: set[str] = set()
        records: list[dict[str, str]] = []
        for values in iter_xlsx_rows(archive, sheet_path, shared_strings):
            if len(values) < 4:
                continue
            brand = _collapsed_text(values[0])
            inventory_name = _collapsed_text(values[1])
            serial_number = _collapsed_text(values[2])
            dev_eui = _collapsed_text(values[3]).lower()
            if inventory_name == "sensor_name" or not inventory_name or not dev_eui:
                continue
            if is_ignored_sensor_identity(device_name=inventory_name, dev_eui=dev_eui):
                continue
            if dev_eui in seen_euis:
                continue
            seen_euis.add(dev_eui)
            records.append(
                _build_inventory_record(
                    brand=brand,
                    inventory_name=inventory_name,
                    serial_number=serial_number,
                    dev_eui=dev_eui,
                )
            )
    return records


def _apply_inventory_record(row: dict[str, str], record: dict[str, str]) -> dict[str, str]:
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


def _build_missing_inventory_row(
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
    all_by_eui = _inventory_record_by_eui(inventory_records)
    unique_name_records = _unique_inventory_name_map(inventory_records)
    remaining_by_eui = dict(all_by_eui)

    merged_rows: list[dict[str, str]] = []
    for row in rows:
        record = _match_inventory_record(
            row,
            all_by_eui=all_by_eui,
            unique_name_records=unique_name_records,
            remaining_by_eui=remaining_by_eui,
        )
        if record is not None:
            row = _apply_inventory_record(row, record)
            remaining_by_eui.pop(record["dev_eui"], None)
        merged_rows.append(row)

    for record in inventory_records:
        if record["dev_eui"] in remaining_by_eui:
            merged_rows.append(
                _build_missing_inventory_row(fieldnames=fieldnames, record=record)
            )
    return merged_rows


def _unique_inventory_name_map(records: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Map unambiguous inventory and base names to their device records.

    Args:
        records: Normalized inventory records in workbook order.

    Returns:
        Names present on exactly one record, retaining their record objects.
    """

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


def _inventory_record_by_eui(records: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Index normalized inventory records by device EUI.

    Args:
        records: Normalized inventory records in workbook order.

    Returns:
        EUI keys mapped to the original record objects; later duplicates win.
    """

    return {record["dev_eui"]: record for record in records}


def _inventory_name_candidates(row: dict[str, str]) -> tuple[str, ...]:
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


def _unique_inventory_match(records: list[dict[str, str]]) -> dict[str, str] | None:
    """Return the only matching inventory record when a fallback is unambiguous.

    Args:
        records: Candidate inventory records from one fallback matching rule.

    Returns:
        The single candidate record, or ``None`` when the rule matched none or many.
    """

    if len(records) == 1:
        return records[0]
    return None


def _match_inventory_record_by_eui_hint(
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
    return _unique_inventory_match(
        [
            record
            for record in remaining_by_eui.values()
            if record["dev_eui"].endswith(eui_hint)
        ]
    )


def _match_inventory_record_by_placeholder_family(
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
    return _unique_inventory_match(
        [record for record in remaining_by_eui.values() if record["family_key"] == family]
    )


def _match_inventory_record(
    row: dict[str, str],
    *,
    all_by_eui: dict[str, dict[str, str]],
    unique_name_records: dict[str, dict[str, str]],
    remaining_by_eui: dict[str, dict[str, str]],
) -> dict[str, str] | None:
    """Match a row against remaining records, then its existing EUI across all records.

    Args:
        row: Sensor-sheet row to resolve against inventory records.
        all_by_eui: All inventory records keyed by normalized dev-eui.
        unique_name_records: Inventory records keyed by names that are unique across the
            workbook.
        remaining_by_eui: Unmatched inventory records keyed by normalized dev-eui.

    Returns:
        The best remaining match in EUI, hint, name, then placeholder-family order.
        If none matches, return the existing EUI record from all_by_eui, even if
        already consumed; otherwise return None.
    """

    current_eui = _collapsed_text(row.get("euid")).lower()
    if current_eui and current_eui in remaining_by_eui:
        return remaining_by_eui[current_eui]

    record = _match_inventory_record_by_eui_hint(row, remaining_by_eui)
    if record is not None:
        return record

    for candidate in _inventory_name_candidates(row):
        record = unique_name_records.get(candidate)
        if record is not None and record["dev_eui"] in remaining_by_eui:
            return record

    record = _match_inventory_record_by_placeholder_family(row, remaining_by_eui)
    if record is not None:
        return record

    if current_eui:
        return all_by_eui.get(current_eui)
    return None


__all__ = ["load_inventory_records", "merge_rows_with_inventory"]
