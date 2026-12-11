"""Sensor-location loading helpers for live map catalog tables."""

from __future__ import annotations

import csv
from pathlib import Path
import re
from typing import Any

from GIS.common.coordinate_parsing import parse_first_canonical_coordinate_pair
from sensors.inventory.sensor_altitude_policy import derived_altitude_provenance
from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity
from GIS.common.text_normalization import normalize_eui_hint, normalize_optional_text
from common.values.text_values import collapsed_text as _collapsed_text
from common.values.text_values import identifier_slug as _identifier_slug

DEFAULT_SENSOR_SOURCE = "GIS/data/IHV Sensors.csv"
DEFAULT_INFLUX_DEVICE_SOURCE = "metadata/influxdb device query.csv"
DEFAULT_INFLUX_BUCKET = "ihv"
ALTITUDE_ASL_HEADER = "Altitude ASL (m, NAVD88)"
ALTITUDE_VERTICAL_DATUM = "NAVD88"


def sensor_records_from_csv(
    source: str | Path = DEFAULT_SENSOR_SOURCE,
    *,
    influx_source: str | Path | None = DEFAULT_INFLUX_DEVICE_SOURCE,
) -> list[dict[str, Any]]:
    """Build live-catalog sensor records from the enriched GIS sensor sheet."""

    source_path = Path(source)
    influx_devices = (
        influx_device_names_from_csv(influx_source) if influx_source is not None else {}
    )
    influx_source_uri = str(Path(influx_source)) if influx_source is not None else None
    records: list[dict[str, Any]] = []
    with source_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw_row in reader:
            record = _sensor_record(
                {key: value or "" for key, value in raw_row.items() if key},
                source_uri=str(source_path),
                influx_devices=influx_devices,
                influx_source_uri=influx_source_uri,
            )
            if record is not None:
                records.append(record)
    return records


def influx_device_names_from_csv(source: str | Path) -> dict[str, str]:
    """Load InfluxDB ``device_name`` tag values from an annotated CSV export."""

    source_path = Path(source)
    try:
        with source_path.open("r", encoding="utf-8", newline="") as handle:
            rows = [line for line in handle if not line.startswith("#")]
    except OSError:
        return {}
    devices: dict[str, str] = {}
    for row in csv.DictReader(rows):
        device_name = _collapsed_text(row.get("device_name")) or _collapsed_text(
            row.get("_value")
        )
        if not device_name:
            continue
        devices.setdefault(_device_key(device_name), device_name)
    return devices


def _sensor_record(
    row: dict[str, str],
    *,
    source_uri: str,
    influx_devices: dict[str, str],
    influx_source_uri: str | None,
) -> dict[str, Any] | None:
    """Project one inventory row into a catalog sensor record.

    Args:
        row: One inventory sheet row.
        source_uri: URI of the inventory sheet.
        influx_devices: Influx device names keyed by DevEUI.
        influx_source_uri: URI of the Influx inventory, when one was read.

    Returns:
        The sensor record, or None when the row names no sensor.
    """

    sensor_name = _collapsed_text(row.get("Device Name"))
    dev_eui = normalize_eui_hint(row.get("euid"))
    if not sensor_name or is_ignored_sensor_identity(
        device_name=sensor_name,
        dev_eui=dev_eui,
    ):
        return None
    coordinates, coordinate_source = _sensor_coordinates(row)
    if coordinates is None:
        return None
    lat, lon = coordinates
    label = _collapsed_text(row.get("Label")) or None
    description = _collapsed_text(row.get("Description")) or None
    idb_device_name = _collapsed_text(row.get("IDB Device Name")) or None
    record: dict[str, Any] = {
        "sensor_id": _sensor_id(sensor_name),
        "sensor_name": sensor_name,
        "block_id": normalize_optional_text(row.get("Block")) or None,
        "label": label,
        "description": description,
        "slope": _collapsed_text(row.get("Slope")) or None,
        "fix": _collapsed_text(row.get("Fix")) or None,
        "idb_device_name": idb_device_name,
        "dev_eui": dev_eui,
        "source_uri": source_uri,
        "source_references": [source_uri],
        "coordinate_source": coordinate_source,
        "latitude": lat,
        "longitude": lon,
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
    }
    altitude_text = _collapsed_text(row.get(ALTITUDE_ASL_HEADER))
    if altitude_text:
        try:
            record["altitude_asl_m"] = float(altitude_text)
            record["altitude_vertical_datum"] = ALTITUDE_VERTICAL_DATUM
            record.update(
                derived_altitude_provenance(
                    device_name=sensor_name,
                    dev_eui=dev_eui,
                )
            )
        except ValueError:
            pass
    influx_device_name = _matching_influx_device(row, influx_devices)
    if influx_device_name:
        record["influx_bucket"] = DEFAULT_INFLUX_BUCKET
        record["influx_device_id"] = influx_device_name
        record["influx_tags"] = {"device_name": influx_device_name}
        if influx_source_uri:
            record["influx_tag_source"] = influx_source_uri
            record["source_references"].append(influx_source_uri)
    return record


def _sensor_coordinates(
    row: dict[str, str],
) -> tuple[tuple[float, float] | None, str | None]:
    """Read one sensor's position and the source it came from.

    Returns:
        The coordinate pair and its source name, or two None values when the row
        carries no usable position.
    """

    postgis = parse_first_canonical_coordinate_pair(row.get("PostGIS coords"))
    if postgis is not None:
        return postgis, "postgis"
    return None, None


def _sensor_id(sensor_name: str) -> str:
    """Build one stable catalog identifier from a sensor name.

    A name that slugs to nothing falls back to a fixed suffix, so every sensor still
    receives an identifier.
    """

    slug = _identifier_slug(sensor_name)
    return f"sensor:{slug or 'unnamed'}"


def _matching_influx_device(
    row: dict[str, str],
    influx_devices: dict[str, str],
) -> str | None:
    """Return the Influx device name matching one GIS sensor row."""

    for value in (row.get("IDB Device Name"), row.get("Device Name")):
        key = _device_key(value)
        if key in influx_devices:
            return influx_devices[key]
    return None


def _device_key(value: Any) -> str:
    """Normalize GIS and Influx device names for matching."""

    text = _collapsed_text(value)
    text = re.sub(r"\s*\([^)]*\)", "", text).strip()
    return text.lower()
