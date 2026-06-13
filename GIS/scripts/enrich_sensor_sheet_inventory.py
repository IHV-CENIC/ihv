"""Inventory and workbook helpers for sensor-sheet enrichment."""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from typing import Any

try:
    from GIS.scripts.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/scripts.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from GIS.scripts.text_normalization import normalize_eui_hint, normalize_text  # noqa: E402

XLSX_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
XLSX_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
INVENTORY_SUFFIX_RE = re.compile(r"\s+\([^)]*\)$")
FAMILY_SUFFIX_RE = re.compile(r"^(.*?)-(?:[0-9]+|[A-Fa-f0-9]{5}|#+)$")


def inventory_base_name(value: Any) -> str:
    """Strip trailing parenthetical suffixes from an inventory device name."""
    return INVENTORY_SUFFIX_RE.sub("", normalize_text(value))


def family_key(value: Any) -> str:
    """Reduce an inventory name to the family key used for fuzzy matching."""
    normalized = inventory_base_name(value)
    match = FAMILY_SUFFIX_RE.match(normalized)
    if match is not None:
        return match.group(1)
    return normalized


def default_description(inventory_name: str) -> str:
    """Return the default description text for a recognized inventory device name."""
    name = normalize_text(inventory_name)
    upper_name = name.upper()
    base_name = inventory_base_name(name)
    if base_name.startswith("EM500-CO2-915M"):
        return (
            "LoRaWAN CO₂, temperature, and humidity sensor "
            "(Milesight EM500 series, 915 MHz)."
        )
    if base_name.startswith("EM500-PP"):
        return "Milesight EM500 pulse-count interface for external sensors/meters (LoRaWAN)."
    if base_name.startswith("SDI-12-LS-US915"):
        if "ATMOS 41" in upper_name:
            return "LoRaWAN SDI-12 interface node for ATMOS 41 weather station (US915 band)."
        return "LoRaWAN SDI-12 interface node for soil matric sensor (US915 band)."
    if base_name.startswith("SE01-LS"):
        return (
            "LoRaWAN soil/environment sensor node (SenseEdge series) "
            "for field environmental monitoring."
        )
    if base_name.startswith("SE0X-LS"):
        return "LoRaWAN SenseEdge environmental sensor node - Quad Version"
    if name.startswith("SenseCAP S2103 CO2"):
        return (
            "SenseCAP S2103 LoRaWAN CO₂, temperature, and humidity "
            "environmental sensor."
        )
    if name.startswith("EM300-DI"):
        return "Milesight EM300-DI dry-contact / pulse-counter sensor (LoRaWAN)."
    if name.startswith("RAK12027"):
        return "RAK12027 WisBlock seismic / earthquake sensor (LoRaWAN)."
    if name.startswith("RS485-LS-US915"):
        return "LoRaWAN RS485 interface node (US915 band)."
    return ""


def xlsx_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    """Return the shared-string table from an XLSX workbook archive."""
    try:
        payload = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []

    root = ET.fromstring(payload)
    strings: list[str] = []
    for item in root.findall("m:si", XLSX_NS):
        strings.append("".join(text.text or "" for text in item.iterfind(".//m:t", XLSX_NS)))
    return strings


def xlsx_sheet_targets(archive: zipfile.ZipFile) -> dict[str, str]:
    """Map workbook sheet names to their XML member paths inside an XLSX archive."""
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    rel_by_id = {
        rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
        for rel in relationships
        if rel.attrib.get("Id") and rel.attrib.get("Target")
    }

    targets: dict[str, str] = {}
    sheets = workbook.find("m:sheets", XLSX_NS)
    if sheets is None:
        return targets
    rel_attr = f"{{{XLSX_REL_NS}}}id"
    for sheet in sheets:
        name = sheet.attrib.get("name", "")
        rel_id = sheet.attrib.get(rel_attr, "")
        target = rel_by_id.get(rel_id, "")
        if name and target:
            targets[name] = f"xl/{target.lstrip('/')}"
    return targets


def xlsx_cell_text(cell: ET.Element, shared_strings: list[str]) -> str:
    """Resolve the text value for one XLSX cell element."""
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.iterfind(".//m:t", XLSX_NS))
    value = cell.find("m:v", XLSX_NS)
    if value is None:
        return ""
    if cell_type == "s":
        index = int(value.text or "0")
        if 0 <= index < len(shared_strings):
            return shared_strings[index]
        return ""
    return value.text or ""


def iter_xlsx_rows(
    archive: zipfile.ZipFile,
    sheet_path: str,
    shared_strings: list[str],
) -> list[list[str]]:
    """Return each worksheet row as a list of resolved cell-text values."""
    worksheet = ET.fromstring(archive.read(sheet_path))
    sheet_data = worksheet.find("m:sheetData", XLSX_NS)
    if sheet_data is None:
        return []

    rows: list[list[str]] = []
    for row in sheet_data.findall("m:row", XLSX_NS):
        values = [xlsx_cell_text(cell, shared_strings) for cell in row.findall("m:c", XLSX_NS)]
        rows.append(values)
    return rows


def load_inventory_records(path: Path) -> list[dict[str, str]]:
    """Load the unique inventory device records from the workbook Devices sheet."""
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
            brand = normalize_text(values[0])
            inventory_name = normalize_text(values[1])
            serial_number = normalize_text(values[2])
            dev_eui = normalize_text(values[3]).lower()
            if inventory_name == "sensor_name" or not inventory_name or not dev_eui:
                continue
            if dev_eui in seen_euis:
                continue
            seen_euis.add(dev_eui)
            records.append(
                {
                    "brand": brand,
                    "inventory_name": inventory_name,
                    "base_name": inventory_base_name(inventory_name),
                    "serial_number": serial_number,
                    "dev_eui": dev_eui,
                    "description": default_description(inventory_name),
                    "family_key": family_key(inventory_name),
                }
            )
    return records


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


def match_inventory_record(
    row: dict[str, str],
    *,
    all_by_eui: dict[str, dict[str, str]],
    unique_name_records: dict[str, dict[str, str]],
    remaining_by_eui: dict[str, dict[str, str]],
) -> dict[str, str] | None:
    """Match one sheet row to the best remaining inventory record."""
    current_eui = normalize_text(row.get("euid")).lower()
    if current_eui and current_eui in remaining_by_eui:
        return remaining_by_eui[current_eui]

    eui_hint = normalize_eui_hint(row.get("Match with EUI"))
    if eui_hint:
        suffix_matches = [
            record
            for record in remaining_by_eui.values()
            if record["dev_eui"].endswith(eui_hint)
        ]
        if len(suffix_matches) == 1:
            return suffix_matches[0]

    name_candidates = [
        normalize_text(row.get("IDB Device Name")),
        inventory_base_name(row.get("IDB Device Name")),
        normalize_text(row.get("Device Name")),
        inventory_base_name(row.get("Device Name")),
    ]
    for candidate in name_candidates:
        record = unique_name_records.get(candidate)
        if record is not None and record["dev_eui"] in remaining_by_eui:
            return record

    device_name = normalize_text(row.get("Device Name"))
    if "###" in device_name:
        family = family_key(device_name)
        family_matches = [
            record
            for record in remaining_by_eui.values()
            if record["family_key"] == family
        ]
        if len(family_matches) == 1:
            return family_matches[0]

    if current_eui:
        return all_by_eui.get(current_eui)
    return None


def apply_inventory_record(row: dict[str, str], record: dict[str, str]) -> dict[str, str]:
    """Overlay the selected inventory record onto one sheet row."""
    updated = dict(row)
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
