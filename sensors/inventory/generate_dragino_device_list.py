"""Generate a credential-free DEUI_File for the Dragino v1.1 desktop utility."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import re
from collections.abc import Sequence

from GIS.scripts.gis_files import SENSOR_INVENTORY_CSV
from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INVENTORY = SENSOR_INVENTORY_CSV
DEFAULT_OUTPUT = REPO_ROOT / "_private" / "dragino-devices.txt"
HEADER = "SN,DEV_EUI,APP_EUI,APP_KEY,Dev_ADDR,NETSKEY,APPSKEY,\n"
FAMILY = re.compile(r"^(SDI-12|SE01|SE0X)-(LB|LS)(?:-|$)", re.IGNORECASE)


def inventory_devices(path: Path) -> list[tuple[str, str]]:
    """Read supported IHV transmitters and merge probe rows by DevEUI."""
    devices: dict[str, str] = {}
    names: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"Device Name", "IDB Device Name", "euid"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(
                "Inventory requires Device Name, IDB Device Name, and euid columns"
            )
        for number, row in enumerate(reader, start=2):
            name = (row["IDB Device Name"] or row["Device Name"] or "").strip()
            if not FAMILY.match(name):
                continue
            eui = (row["euid"] or "").strip().upper()
            if is_ignored_sensor_identity(device_name=name, dev_eui=eui):
                continue
            if not re.fullmatch(r"[0-9A-F]{16}", eui):
                raise ValueError(f"Inventory row {number}: expected a 16-character DevEUI")
            name = name.split(" (", 1)[0].strip().upper()
            if any(character in name for character in ",\r\n"):
                raise ValueError(f"Inventory row {number}: device name contains a delimiter")
            if eui in devices and devices[eui] != name:
                raise ValueError(f"Inventory row {number}: conflicting names for one DevEUI")
            if name in names and names[name] != eui:
                raise ValueError(f"Inventory row {number}: conflicting DevEUIs for one name")
            devices[eui] = name
            names[name] = eui
    if not devices:
        raise ValueError("Inventory contains no supported Dragino transmitters")
    return sorted((name, eui) for eui, name in devices.items())


def write_device_list(path: Path, devices: Sequence[tuple[str, str]]) -> None:
    """Write seven comma-terminated fields without replacing an existing file.

    The vendor v1.1 importer skips the header and reads DevEUI from field two. Its
    password comes from the final 16 characters of field seven, APPSKEY. Leave
    that field empty so the operator supplies the shipped OTA password manually.
    """
    content = HEADER + "".join(f"{name},{eui},,,,,,\n" for name, eui in devices)
    content.encode("ascii")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="ascii", newline="") as stream:
        stream.write(content)


def main(argv: Sequence[str] | None = None) -> int:
    """Generate the selection file from the inventory without reading credentials."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        devices = inventory_devices(args.inventory)
        write_device_list(args.output, devices)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Device list generation failed: {error}\n")
    print(f"Wrote {len(devices)} Dragino transmitters to {args.output}")
    print("OTA passwords are blank. Enter the selected sensor's shipped password manually.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
