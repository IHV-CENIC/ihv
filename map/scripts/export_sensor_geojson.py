#!/usr/bin/env python3
"""Export the verified sensor inventory for the static map frontend."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from map.ingestion.sensors import (
    DEFAULT_INFLUX_DEVICE_SOURCE,
    DEFAULT_SENSOR_SOURCE,
    sensor_records_from_csv,
)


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


def _collection(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a GeoJSON FeatureCollection with the complete sensor extent."""

    features = [_feature(record) for record in records]
    coordinates = [feature["geometry"]["coordinates"] for feature in features]
    return {
        "type": "FeatureCollection",
        "bbox": [
            min(coordinate[0] for coordinate in coordinates),
            min(coordinate[1] for coordinate in coordinates),
            max(coordinate[0] for coordinate in coordinates),
            max(coordinate[1] for coordinate in coordinates),
        ],
        "features": features,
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

    payload = _collection(
        sensor_records_from_csv(args.source, influx_source=args.influx_device_source)
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {len(payload['features'])} sensors to {args.output}")


if __name__ == "__main__":
    main()
