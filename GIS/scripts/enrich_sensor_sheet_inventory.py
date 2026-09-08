"""Inventory workbook loading and record helpers for sensor-sheet enrichment."""

from __future__ import annotations

import zipfile
from pathlib import Path

from GIS.scripts import sensor_inventory_names as inventory_names
from GIS.scripts.sensor_inventory_policy import is_ignored_sensor_identity
from GIS.scripts.xlsx_workbook import (
    iter_xlsx_rows,
    xlsx_shared_strings,
    xlsx_sheet_targets,
)
from scripts.text_values import collapsed_text as _collapsed_text


def build_inventory_record(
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
                build_inventory_record(
                    brand=brand,
                    inventory_name=inventory_name,
                    serial_number=serial_number,
                    dev_eui=dev_eui,
                )
            )
    return records
