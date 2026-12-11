"""Check inventory selection and the Dragino v1.1 import-file contract."""

from __future__ import annotations

import csv
from pathlib import Path
import re

import pytest

from sensors.inventory.generate_dragino_device_list import inventory_devices, main


def write_inventory(path: Path, rows: list[tuple[str, str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Device Name", "IDB Device Name", "euid"])
        writer.writerows(rows)


def test_exports_parent_once_with_no_credentials(tmp_path: Path) -> None:
    """Export each supported Dragino parent once by DevEUI with every key field empty."""
    inventory = tmp_path / "inventory.csv"
    output = tmp_path / "devices.txt"
    write_inventory(
        inventory,
        [
            ("SE0X-LS-1 Sensor 2", "SE0X-LS-1", "a84041d7245dcd90"),
            ("SE0X-LS-1", "SE0X-LS-1", "A84041D7245DCD90"),
            ("Apogee UV", "SDI-12-LS-US915-6 ( Apogee )", "a8404117585fd05d"),
            ("Milesight", "EM500-PP-4842", "24e124126e471477"),
            ("SE01-LS-1", "", "a8404169155dcab2"),
            ("SE01-LS-2", "SE01-LS-2", "a84041e1ad5c46f8"),
        ],
    )

    assert main(["--inventory", str(inventory), "--output", str(output)]) == 0

    # The v1.1 importer splits comma-terminated fields, skips line one, and
    # takes the second field and the suffix of the seventh field.
    lines = output.read_text(encoding="ascii").splitlines()
    assert lines[0] == "SN,DEV_EUI,APP_EUI,APP_KEY,Dev_ADDR,NETSKEY,APPSKEY,"
    fields = [re.findall(r"(.*?),", line) for line in lines[1:]]
    assert all(len(row) == 7 for row in fields)
    assert [row[1] for row in fields] == [
        "A8404117585FD05D",
        "A8404169155DCAB2",
        "A84041D7245DCD90",
    ]
    assert fields[0][0] == "SDI-12-LS-US915-6"
    assert all(row[2:] == [""] * 5 for row in fields)
    assert all(row[6][16:] == "" for row in fields)


@pytest.mark.parametrize(
    "rows, message",
    [
        ([("SE01-LS-1", "", "not-an-eui")], "16-character DevEUI"),
        (
            [
                ("SE01-LS-1", "", "a8404169155dcab2"),
                ("SE01-LS-2", "", "a8404169155dcab2"),
            ],
            "conflicting names",
        ),
        (
            [
                ("SE01-LS-1", "", "a8404169155dcab2"),
                ("SE01-LS-1", "", "a8404101e35dd92b"),
            ],
            "conflicting DevEUIs",
        ),
        ([("EM500-PP-4842", "", "24e124126e471477")], "no supported Dragino"),
        ([("SE01-LS-1,extra", "", "a8404169155dcab2")], "delimiter"),
    ],
)
def test_rejects_ambiguous_inventory(
    tmp_path: Path, rows: list[tuple[str, str, str]], message: str
) -> None:
    """Reject a bad DevEUI, conflicting rows, no Dragino device, or a comma in a name."""
    inventory = tmp_path / "inventory.csv"
    write_inventory(inventory, rows)
    with pytest.raises(ValueError, match=message):
        inventory_devices(inventory)


def test_bad_inventory_preserves_existing_output(tmp_path: Path) -> None:
    """Exit with an error and keep the existing output file when the inventory is bad."""
    inventory = tmp_path / "inventory.csv"
    output = tmp_path / "devices.txt"
    inventory.write_text("wrong,columns\n", encoding="utf-8")
    output.write_text("existing device file\n", encoding="ascii")
    with pytest.raises(SystemExit) as error:
        main(["--inventory", str(inventory), "--output", str(output)])
    assert error.value.code == 1
    assert output.read_text() == "existing device file\n"


def test_refuses_to_replace_a_file_with_added_credentials(tmp_path: Path) -> None:
    """Exit with an error rather than overwrite an existing device file that we edited."""
    inventory = tmp_path / "inventory.csv"
    output = tmp_path / "devices.txt"
    write_inventory(inventory, [("SE01-LS-1", "", "a8404169155dcab2")])
    output.write_text("operator-edited file\n", encoding="ascii")
    with pytest.raises(SystemExit) as error:
        main(["--inventory", str(inventory), "--output", str(output)])
    assert error.value.code == 1
    assert output.read_text() == "operator-edited file\n"
