"""Read the published field inventory and export surveyed SE0X probe locations."""

from collections.abc import Iterator
import re
from typing import Any

from api_capture import request_json


INVENTORY_URL = (
    "https://gitlab.nrp-nautilus.io/api/v4/projects/ihv-cenic1%2Fihv/repository/files/"
    "sensors%2Fdata%2Fdevice_block_map.json/raw?ref=main"
)
EXCLUDED_NAMES = {"em300-di", "rak12027 earthquake sensor"}
EXCLUDED_DEV_EUIS = {"24e124136f206762", "ac1f09fffe187239"}
PROBE_CHANNEL = re.compile(r" Sensor ([1-4])$")
DEVICE_EUI = re.compile(r"[0-9a-fA-F]{16}")
PROBE_COLUMNS = (
    "device_name",
    "dev_eui",
    "probe_channel",
    "block",
    "label",
    "slope",
    "fix",
    "latitude",
    "longitude",
    "altitude_asl_m",
)


def in_scope(row: dict[str, Any], *, name: str = "", dev_eui: str = "") -> bool:
    """Exclude the retired pulse and seismic sensors by name or immutable DevEUI."""
    if not isinstance(row, dict):
        raise ValueError("The published device map contains an invalid record.")
    name = str(row.get("device_name") or name).strip().casefold()
    eui = str(row.get("dev_eui") or dev_eui or row.get("eui_hint") or "").casefold()
    return name not in EXCLUDED_NAMES and eui not in EXCLUDED_DEV_EUIS


def load_device_map() -> dict[str, Any]:
    """Fetch the public release and keep its JSON schema and in-scope field records."""
    mapping = request_json(INVENTORY_URL)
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


def probe_locations(mapping: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield one surveyed row for each SE0X device and numbered probe channel."""
    seen = set()
    for device in mapping["devices"]:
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
        key = (eui.casefold(), channel)
        if key in seen:
            raise ValueError(f"Duplicate quad probe channel {channel} on {name}.")
        seen.add(key)
        row = {column: device.get(column) for column in PROBE_COLUMNS}
        row["probe_channel"] = channel
        yield row
