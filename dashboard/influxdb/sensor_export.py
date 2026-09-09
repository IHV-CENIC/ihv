"""Filter public sensor observations and export their canonical measurement values."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path

import pandas as pd
from influxdb_client import InfluxDBClient

from dashboard.influxdb.sensor_notebook import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    DEFAULT_URL,
    PUBLIC_READ_TOKEN,
)
from scripts.time_helpers import parse_aware_rfc3339_utc


CATALOG_PATH = Path(__file__).resolve().parents[1] / "device_block_map.json"
COLUMNS = ["timestamp", "device_name", "sensor_type", "block", "measurement", "value"]


@dataclass(frozen=True)
class ExportFilters:
    """Select a UTC time interval and optional fleet categories or measurements."""

    start: str
    stop: str
    sensor_types: tuple[str, ...] = ()
    blocks: tuple[str, ...] = ()
    device_names: tuple[str, ...] = ()
    measurements: tuple[str, ...] = ()


def sensor_catalog() -> pd.DataFrame:
    """List current fleet names and block assignments from the checked-in map."""
    entries = json.loads(CATALOG_PATH.read_text())["by_device_name"]
    return pd.DataFrame(
        [
            {
                "device_name": name,
                "sensor_type": "SE01-LS"
                if name.startswith("SE01-LS-")
                else entry["application_name"],
                "block": entry["block"],
            }
            for name, entry in entries.items()
            if name != "EM300-DI"
        ]
    )


def load_sensor_export(filters: ExportFilters) -> pd.DataFrame:
    """Read a bounded public interval, without loading private environment credentials.

    The start is inclusive and the stop is exclusive. Block labels describe the current
    fleet map, not the device location at each historical observation.
    """
    start = parse_aware_rfc3339_utc(filters.start)
    stop = parse_aware_rfc3339_utc(filters.stop)
    if start >= stop:
        raise ValueError("Export start must be before stop.")
    catalog = sensor_catalog()
    for column, selected in (
        ("sensor_type", filters.sensor_types),
        ("block", filters.blocks),
        ("device_name", filters.device_names),
    ):
        if selected:
            catalog = catalog[catalog[column].isin(selected)]
    if catalog.empty:
        raise ValueError("No fleet devices match the export filters.")
    query = [
        f"from(bucket: {json.dumps(DEFAULT_BUCKET)})",
        f"  |> range(start: time(v: {json.dumps(start.isoformat())}), "
        f"stop: time(v: {json.dumps(stop.isoformat())}))",
        '  |> filter(fn: (r) => r["_field"] == "value")',
        '  |> filter(fn: (r) => contains(value: r["device_name"], '
        f"set: {json.dumps(catalog['device_name'].tolist())}))",
    ]
    if filters.measurements:
        query.append(
            '  |> filter(fn: (r) => contains(value: r["_measurement"], '
            f"set: {json.dumps(list(filters.measurements))}))"
        )
    query.append('  |> keep(columns: ["_time", "device_name", "_measurement", "_value"])')
    with InfluxDBClient(
        url=DEFAULT_URL, token=PUBLIC_READ_TOKEN, org=DEFAULT_ORG, timeout=120_000
    ) as client:
        records = [
            {
                "timestamp": record.get_time(),
                "device_name": record.values["device_name"],
                "measurement": record.get_measurement(),
                "value": record.get_value(),
            }
            for record in client.query_api().query_stream(query="\n".join(query))
        ]
    if not records:
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.DataFrame.from_records(records)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.merge(catalog, on="device_name", how="inner", validate="many_to_one")
    return frame[COLUMNS].sort_values(
        ["timestamp", "device_name", "measurement"], ignore_index=True
    )


def write_sensor_export(frame: pd.DataFrame, destination: Path) -> Path:
    """Write CSV, JSON, or Excel with UTC text timestamps and no file replacement."""
    suffix = destination.suffix.lower()
    if suffix not in {".csv", ".json", ".xlsx"}:
        raise ValueError("Export format must be CSV, JSON, or XLSX.")
    if suffix == ".xlsx" and len(frame) > 1_048_575:
        raise ValueError("Excel row limit exceeded. Use CSV or JSON.")
    output = frame[COLUMNS].copy()
    output["timestamp"] = output["timestamp"].map(
        lambda value: value.isoformat() if isinstance(value, datetime) else value
    )
    output = output.astype(object).where(pd.notna(output), None)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        if suffix == ".csv":
            stream.write(output.to_csv(index=False).encode("utf-8"))
        elif suffix == ".json":
            stream.write(
                json.dumps(
                    output.to_dict("records"), ensure_ascii=False, allow_nan=False
                ).encode("utf-8")
            )
        else:
            with pd.ExcelWriter(stream, engine="openpyxl") as writer:
                output.to_excel(writer, sheet_name="sensor_data", index=False)
                for row in writer.sheets["sensor_data"].iter_rows():
                    for cell in row:
                        if cell.data_type == "f":
                            cell.data_type = "s"
    return destination
