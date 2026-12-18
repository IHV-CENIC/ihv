"""Read the published field inventory and export surveyed SE0X probe locations."""

import math
import re
from typing import Any

from sensors.influxdb.public_pages import request_json


INVENTORY_URL = (
    "https://gitlab.nrp-nautilus.io/api/v4/projects/ihv-cenic1%2Fihv/repository/files/"
    "sensors%2Fdata%2Fdevice_block_map.json/raw?ref=main"
)
EXCLUDED_NAMES = {"em300-di", "rak12027 earthquake sensor"}
EXCLUDED_DEV_EUIS = {"24e124136f206762", "ac1f09fffe187239"}
PROBE_CHANNEL = re.compile(r" Sensor ([1-4])$")
DEVICE_EUI = re.compile(r"[0-9a-fA-F]{16}")
PROBE_COORDINATES = ("latitude", "longitude", "altitude_asl_m")
PROBE_LOCATION_COLUMNS = tuple(f"probe_{field}" for field in PROBE_COORDINATES)


def in_scope(row: dict[str, Any], *, name: str = "", dev_eui: str = "") -> bool:
    """Exclude the retired pulse and seismic sensors by name or immutable DevEUI."""
    if not isinstance(row, dict):
        raise ValueError("The published device map contains an invalid record.")
    name = str(row.get("device_name") or name).strip().casefold()
    eui = str(row.get("dev_eui") or dev_eui or "").casefold()
    return name not in EXCLUDED_NAMES and eui not in EXCLUDED_DEV_EUIS


def omit_eui_hints(value: Any) -> Any:
    """Drop the private matching field from older published inventory responses."""
    if isinstance(value, dict):
        return {key: omit_eui_hints(item) for key, item in value.items() if key != "eui_hint"}
    if isinstance(value, list):
        return [omit_eui_hints(item) for item in value]
    return value


def load_device_map() -> dict[str, Any]:
    """Fetch the public release and keep its JSON schema and in-scope field records."""
    mapping = omit_eui_hints(request_json(INVENTORY_URL))
    for section, expected in (
        ("sources", dict),
        ("summary", dict),
        ("by_device_name", dict),
        ("by_dev_eui", dict),
        ("by_block", dict),
        ("devices", list),
        ("unresolved", list),
    ):
        if not isinstance(mapping.get(section), expected):
            raise ValueError(f"The published device map has an invalid {section} section.")
    live_count = mapping["summary"].get("live_device_count")
    if type(live_count) is not int or live_count < len(mapping["by_dev_eui"]):
        raise ValueError("The published device map has an invalid live device count.")

    by_name = {
        name: row
        for name, row in mapping["by_device_name"].items()
        if in_scope(row, name=name)
    }
    by_eui = {
        eui: row for eui, row in mapping["by_dev_eui"].items() if in_scope(row, dev_eui=eui)
    }
    by_block = {}
    for block, entries in mapping["by_block"].items():
        if not isinstance(entries, list):
            raise ValueError("The published device map contains an invalid block.")
        rows = [row for row in entries if in_scope(row)]
        if rows:
            by_block[block] = rows
    devices = [row for row in mapping["devices"] if in_scope(row)]
    unresolved = [row for row in mapping["unresolved"] if in_scope(row)]
    return {
        **mapping,
        "summary": {
            **mapping["summary"],
            "live_device_count": live_count - (len(mapping["by_dev_eui"]) - len(by_eui)),
            "resolved_count": len(devices),
            "unresolved_count": len(unresolved),
            "block_count": len(by_block),
        },
        "by_device_name": by_name,
        "by_dev_eui": by_eui,
        "by_block": by_block,
        "devices": devices,
        "unresolved": unresolved,
    }


def load_probe_locations() -> dict[tuple[str, int], dict[str, float | None]]:
    """Index the published survey coordinates by DevEUI and numbered channel."""
    locations: dict[tuple[str, int], dict[str, float | None]] = {}
    for device in load_device_map()["devices"]:
        if device.get("application_name") != "SE0X-LS":
            continue
        label = device.get("label")
        if not isinstance(label, str):
            continue
        match = PROBE_CHANNEL.search(label)
        if match is None:
            continue
        channel = int(match[1])
        name = device.get("device_name") or label
        eui = device.get("dev_eui")
        if not isinstance(eui, str) or not DEVICE_EUI.fullmatch(eui):
            raise ValueError(f"Missing or invalid dev_eui for {name}, channel {channel}.")
        for field, maximum in (("latitude", 90), ("longitude", 180)):
            coordinate = device.get(field)
            if type(coordinate) not in (int, float) or not -maximum <= coordinate <= maximum:
                raise ValueError(f"Missing or invalid {field} for {name}, channel {channel}.")
        elevation = device.get("altitude_asl_m")
        if elevation is not None and (
            type(elevation) not in (int, float) or not math.isfinite(elevation)
        ):
            raise ValueError(f"Invalid altitude_asl_m for {name}, channel {channel}.")
        key = (eui.casefold(), channel)
        if key in locations:
            raise ValueError(f"Duplicate quad probe channel {channel} on {name}.")
        locations[key] = {f"probe_{field}": device.get(field) for field in PROBE_COORDINATES}
    return locations
