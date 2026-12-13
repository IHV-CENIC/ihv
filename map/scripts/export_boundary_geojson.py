#!/usr/bin/env python3
"""Export typed vineyard-block and UgCS route boundaries for the static map frontend."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ingestion.catalog.live.postgis_reference import load_postgis_boundary_records
from map.scripts.frontend_geojson import build_feature_collection
from common.io.json_helpers import write_json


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


def main() -> None:
    """Export boundary GeoJSON from the canonical live PostGIS source."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=Path("map/frontend/public/boundaries.geojson"),
        type=Path,
    )
    args = parser.parse_args()

    payload = build_feature_collection(
        (_feature(record), record["bbox"]) for record in load_postgis_boundary_records()
    )
    write_json(args.output, payload, create_parents=True, compact=True)
    print(f"wrote {len(payload['features'])} boundaries to {args.output}")


if __name__ == "__main__":
    main()
