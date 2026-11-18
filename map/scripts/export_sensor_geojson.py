#!/usr/bin/env python3
"""Export the verified sensor inventory for the static map frontend."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ingestion.catalog.sensor_catalog import (
    DEFAULT_INFLUX_DEVICE_SOURCE,
    DEFAULT_SENSOR_SOURCE,
    sensor_records_from_csv,
)
from map.scripts.frontend_geojson import build_feature_collection
from common.io.json_helpers import write_json


def _feature(record: dict[str, Any]) -> dict[str, Any]:
    """Convert one sensor inventory record into a minimal public map feature."""

    return {
        "type": "Feature",
        "id": record["sensor_id"],
        "properties": {
            "sensor_id": record["sensor_id"],
            "sensor_name": record["sensor_name"],
            "block_id": record["block_id"],
            "label": record["label"],
            "description": record["description"],
            "influx_device_id": record.get("influx_device_id"),
        },
        "geometry": record["geometry"],
    }


def main() -> None:
    """Export sensor GeoJSON from the canonical GIS and Influx inventory sheets."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=DEFAULT_SENSOR_SOURCE, type=Path)
    parser.add_argument(
        "--influx-device-source",
        default=DEFAULT_INFLUX_DEVICE_SOURCE,
        type=Path,
    )
    parser.add_argument(
        "--output",
        default=Path("map/frontend/public/sensors.geojson"),
        type=Path,
    )
    args = parser.parse_args()

    records = sensor_records_from_csv(
        args.source,
        influx_source=args.influx_device_source,
    )
    payload = build_feature_collection(
        (
            _feature(record),
            (
                record["geometry"]["coordinates"][0],
                record["geometry"]["coordinates"][1],
                record["geometry"]["coordinates"][0],
                record["geometry"]["coordinates"][1],
            ),
        )
        for record in records
    )
    write_json(args.output, payload, create_parents=True, compact=True)
    print(f"wrote {len(payload['features'])} sensors to {args.output}")


if __name__ == "__main__":
    main()
