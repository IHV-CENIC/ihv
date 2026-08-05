#!/usr/bin/env python3
"""Export typed vineyard-block and UgCS route boundaries for the static map frontend."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from map.ingestion.postgis_reference import load_postgis_boundary_records


def _feature(record: dict[str, Any]) -> dict[str, Any]:
    """Convert one live-catalog boundary record into a frontend GeoJSON feature."""

    return {
        "type": "Feature",
        "id": record["boundary_id"],
        "bbox": record["bbox"],
        "properties": {
            "boundary_id": record["boundary_id"],
            "boundary_name": record["boundary_name"],
            "boundary_type": record["boundary_type"],
        },
        "geometry": record["geometry"],
    }


def _collection(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a GeoJSON FeatureCollection with a catalog-compatible overall bbox."""

    features = [_feature(record) for record in records]
    bboxes = [feature["bbox"] for feature in features]
    return {
        "type": "FeatureCollection",
        "bbox": [
            min(bbox[0] for bbox in bboxes),
            min(bbox[1] for bbox in bboxes),
            max(bbox[2] for bbox in bboxes),
            max(bbox[3] for bbox in bboxes),
        ],
        "features": features,
    }


def main() -> None:
    """Export boundary GeoJSON from the canonical live PostGIS source."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=Path("map/frontend/public/boundaries.geojson"),
        type=Path,
    )
    args = parser.parse_args()

    payload = _collection(load_postgis_boundary_records())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {len(payload['features'])} boundaries to {args.output}")


if __name__ == "__main__":
    main()
