"""Publish a pair of public sensor artifacts from one reading stream."""

from collections.abc import Iterable
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from api_capture import CONTRACT
from device_inventory import INVENTORY_URL, PROBE_LOCATION_COLUMNS
from sensors.influxdb.public_readings import METADATA_COLUMNS


LEGACY_COLUMNS = (
    "timestamp",
    "device_name",
    "sensor_type",
    "block",
    "measurement",
    "value",
    "slope",
    "latitude",
    "longitude",
    "label",
    "altitude_asl_m",
)
SNAPSHOT_COLUMNS = (
    *LEGACY_COLUMNS,
    *(key for key in CONTRACT.columns if key != "time" and key not in LEGACY_COLUMNS),
    "probe_channel",
    *PROBE_LOCATION_COLUMNS,
    "depth_cm",
)


def sensor_type(reading: dict[str, Any]) -> str | None:
    """Use the legacy SE01 family label or the public application name."""
    if (reading["device_name"] or "").startswith("SE01-LS-"):
        return "SE01-LS"
    if reading["measurement"].startswith("purpleair_"):
        return "PurpleAir"
    return reading["application_name"]


def build_device_map(
    identities: dict[str, dict[str, Any]],
    measurements: dict[str, set[str]],
    probes: dict[tuple[str, int], dict[str, Any]],
    sources: dict[str, Any],
    count: int,
) -> dict[str, Any]:
    """Index observed devices without inferring IDs or locations for anonymous sensors."""
    by_sensor: dict[str, dict[str, Any]] = {
        alias: {
            **identities[alias],
            "sensor": alias,
            "measurements": sorted(measurements[alias]),
        }
        for alias in sorted(identities)
    }
    devices = []
    unresolved = []
    by_name: dict[str, dict[str, Any]] = {}
    by_eui: dict[str, dict[str, Any]] = {}
    by_block: dict[str, list[dict[str, Any]]] = {}
    for device in sorted(by_sensor.values(), key=lambda item: item["device_name"] or ""):
        name, eui = device["device_name"], device["dev_eui"]
        if not name or not eui:
            unresolved.append(device)
            continue
        if name in by_name or eui in by_eui:
            raise ValueError(f"Public sensors share the device name or DevEUI for {name!r}.")
        devices.append(device)
        by_name[name] = {key: value for key, value in device.items() if key != "device_name"}
        by_eui[eui] = {key: value for key, value in device.items() if key != "dev_eui"}
        by_block.setdefault(device["block"] or "UNASSIGNED", []).append(device)

    return {
        "sources": {**sources, **({"probe_inventory": INVENTORY_URL} if probes else {})},
        "summary": {
            "reading_count": count,
            "observed_sensor_count": len(by_sensor),
            "named_device_count": len(devices),
            "unresolved_count": len(unresolved),
            "block_count": sum(block != "UNASSIGNED" for block in by_block),
        },
        "by_sensor": by_sensor,
        "probe_locations": [probes[key] for key in sorted(probes)],
        "by_device_name": by_name,
        "by_dev_eui": by_eui,
        "by_block": by_block,
        "devices": devices,
        "unresolved": unresolved,
    }


def write_snapshot(
    output: Path, rows: Iterable[dict[str, Any]], sources: dict[str, Any]
) -> dict[str, int]:
    """Write the CSV and map together after the complete public stream succeeds."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Choose a new output directory. {output} already exists.")
    output.parent.mkdir(parents=True, exist_ok=True)
    identities: dict[str, dict[str, Any]] = {}
    measurements: dict[str, set[str]] = {}
    probes: dict[tuple[str, int], dict[str, Any]] = {}
    count = 0
    with TemporaryDirectory(prefix=".sensor-snapshot-", dir=output.parent) as temp_dir:
        stage = Path(temp_dir) / "snapshot"
        stage.mkdir()
        with (stage / "sensor-data.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=SNAPSHOT_COLUMNS)
            writer.writeheader()
            for count, reading in enumerate(rows, start=1):
                alias = reading["sensor"]
                kind = sensor_type(reading)
                metadata = {key: reading[key] for key in METADATA_COLUMNS}
                metadata["sensor_type"] = kind
                if identities.setdefault(alias, metadata) != metadata:
                    raise ValueError(f"Public inventory metadata changed for {alias}.")
                measurements.setdefault(alias, set()).add(reading["measurement"])
                if reading["probe_latitude"] is not None:
                    channel = reading["probe_channel"]
                    probes.setdefault(
                        (alias, channel),
                        {
                            "sensor": alias,
                            "dev_eui": reading["dev_eui"],
                            "probe_channel": channel,
                            **{column: reading[column] for column in PROBE_LOCATION_COLUMNS},
                        },
                    )
                values = {**reading, "timestamp": reading["time"], "sensor_type": kind}
                writer.writerow({key: values[key] for key in SNAPSHOT_COLUMNS})
        mapping = build_device_map(identities, measurements, probes, sources, count)
        with (stage / "device_block_map.json").open("w", encoding="utf-8") as handle:
            json.dump(mapping, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"Choose a new output directory. {output} already exists.")
        stage.rename(output)
    return mapping["summary"]
