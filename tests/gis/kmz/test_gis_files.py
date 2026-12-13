"""Keep the GIS files that commands share named once and present in the checkout."""

from __future__ import annotations

from pathlib import Path

import pytest

from gis.field_capture import drone_schedule_inputs_sources
from gis.kmz import (
    add_block_labels_to_kmz,
    create_sensor_block_kmz,
    create_sensor_label_kmz,
    normalize_ihv_kmz,
    reorganize_kmz_presentation,
)
from gis.common import gis_files
from gis.sensor_sheet import enrich as enrich_sensor_sheet
from gis.sensor_sheet import command as sensor_sheet_command
from sensors.inventory import generate_dragino_device_list

from tests.support.kmz_test_support import REPO_ROOT


@pytest.mark.parametrize(
    ("path", "relative"),
    [
        (gis_files.SENSOR_INVENTORY_CSV, "gis/data/IHV Sensors.csv"),
        (gis_files.DEVICE_INVENTORY_XLSX, "gis/data/IHV-LoRaWAN Devices.xlsx"),
        (gis_files.ARCHIVED_SNAPSHOT_KMZ, "gis/maps/IHV-2026-06-24.kmz"),
    ],
    ids=["sensor-inventory", "device-inventory", "archived-snapshot"],
)
def test_shared_gis_files_exist_where_the_guides_place_them(path: Path, relative: str) -> None:
    """Name files in the checkout, so a moved file fails here before a command runs."""

    assert path == REPO_ROOT / relative
    assert path.is_file()


def test_commands_default_to_the_shared_gis_files() -> None:
    """Default each command to the shared snapshot and inventory paths."""

    snapshot_defaults = {
        add_block_labels_to_kmz.DEFAULT_INPUT,
        add_block_labels_to_kmz.DEFAULT_OUTPUT,
        create_sensor_block_kmz.DEFAULT_INPUT,
        create_sensor_label_kmz.DEFAULT_INPUT,
        normalize_ihv_kmz.DEFAULT_INPUT,
        reorganize_kmz_presentation.DEFAULT_INPUT,
    }
    sensor_inventory_defaults = {
        create_sensor_label_kmz.DEFAULT_SENSORS_CSV,
        normalize_ihv_kmz.DEFAULT_SENSORS_CSV,
        sensor_sheet_command.DEFAULT_SENSOR_CSV,
        generate_dragino_device_list.DEFAULT_INVENTORY,
    }

    assert snapshot_defaults == {gis_files.ARCHIVED_SNAPSHOT_KMZ}
    assert sensor_inventory_defaults == {gis_files.SENSOR_INVENTORY_CSV}
    assert enrich_sensor_sheet.DEFAULT_INVENTORY == gis_files.DEVICE_INVENTORY_XLSX


def test_field_capture_planning_groups_inventory_sensors_by_block() -> None:
    """Read the checked-in inventory and leave out rows without a block and the office."""

    blocks = drone_schedule_inputs_sources.parse_sensor_blocks()

    assert blocks
    assert list(blocks) == sorted(blocks)
    assert all(
        names and all(isinstance(name, str) for name in names) for names in blocks.values()
    )
    assert all(block.strip("- ") for block in blocks)
    assert "office" not in {block.lower() for block in blocks}
