#!/usr/bin/env python3
"""Normalize SE0X placemark names and icon styles inside IHV.kmz."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.kml_text_helpers import is_photo_description as has_photo_description
from scripts.kmz_placemark_normalization import (
    normalize_container_names,
    normalize_device_placemarks,
    normalize_device_placemarks_text,
    sanitize_kml_payload,
)
from scripts.kmz_sensor_description import load_sensor_rows
from scripts.kmz_io import rewrite_kmz_doc
from scripts.se0x_names import normalize_kmz_name

DEFAULT_INPUT = REPO_ROOT / "GIS" / "IHV.kmz"
DEFAULT_SENSORS_CSV = REPO_ROOT / "GIS" / "IHV Sensors.csv"


def update_kmz(input_path: Path, output_path: Path, *, sensors_csv: Path) -> dict[str, Any]:
    """Rewrite the KMZ with normalized device placemarks and descriptions."""
    sensor_rows = load_sensor_rows(sensors_csv)

    def update_doc(kml_payload: bytes) -> tuple[bytes, dict[str, Any]]:
        """Normalize device placemarks and descriptions inside a KMZ payload."""
        kml_payload = sanitize_kml_payload(kml_payload)
        try:
            root = ET.fromstring(kml_payload)
            container_name_count = normalize_container_names(root)
            summary = normalize_device_placemarks(root, sensor_rows=sensor_rows)
            summary["container_name_count"] = container_name_count
            updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        except ET.ParseError:
            updated_kml, summary = normalize_device_placemarks_text(
                kml_payload,
                sensor_rows=sensor_rows,
            )
            summary["container_name_count"] = 0
        updated_kml = sanitize_kml_payload(updated_kml)
        return updated_kml, summary

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
    )


def main() -> int:
    """Run the KMZ normalizer CLI and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--sensors-csv", type=Path, default=DEFAULT_SENSORS_CSV)
    args = parser.parse_args()

    try:
        summary = update_kmz(args.input, args.output, sensors_csv=args.sensors_csv)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"KMZ normalization failed: {exc}", file=sys.stderr)
        return 1

    print(f"Reference style: {summary['reference_style']}")
    print(f"Container names updated: {summary['container_name_count']}")
    print(f"Renamed placemarks: {summary['renamed_count']}")
    print(f"Restyled placemarks: {summary['styled_count']}")
    print(f"Description updates: {summary['description_count']}")
    print("Parent placemarks present: " + ", ".join(summary["parent_present"]))
    print("Parent placemarks missing: " + ", ".join(summary["parent_missing"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
