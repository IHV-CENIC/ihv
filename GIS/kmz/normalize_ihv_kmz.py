#!/usr/bin/env python3
"""Normalize SE0X placemark names and icon styles inside IHV.kmz."""

from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from GIS.kmz.kmz_command import add_kmz_path_arguments, run_kmz_command
from GIS.kmz.kmz_io import rewrite_kmz_tree
from GIS.kmz.kmz_placemark_normalization import (
    normalize_container_names,
    normalize_device_placemarks,
    sanitize_kml_payload,
)
from GIS.kmz.kmz_sensor_description import load_sensor_rows

GIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = GIS_ROOT.parent
DEFAULT_INPUT = GIS_ROOT / "IHV.kmz"
DEFAULT_SENSORS_CSV = GIS_ROOT / "IHV Sensors.csv"


def update_kmz(input_path: Path, output_path: Path, *, sensors_csv: Path) -> dict[str, Any]:
    """Rewrite the KMZ with normalized device placemarks and descriptions."""
    sensor_rows = load_sensor_rows(sensors_csv)

    def update_tree(root: ET.Element) -> dict[str, Any]:
        """Normalize device placemarks and descriptions inside a parsed KML tree."""
        container_name_count = normalize_container_names(root)
        summary = normalize_device_placemarks(root, sensor_rows=sensor_rows)
        summary["container_name_count"] = container_name_count
        return summary

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
        input_transform=sanitize_kml_payload,
        output_transform=sanitize_kml_payload,
    )


def main() -> int:
    """Run the KMZ normalizer CLI.

    Returns:
        A process-style exit code.
    """
    parser = argparse.ArgumentParser()
    add_kmz_path_arguments(
        parser,
        default_input=DEFAULT_INPUT,
        default_output=DEFAULT_INPUT,
    )
    parser.add_argument("--sensors-csv", type=Path, default=DEFAULT_SENSORS_CSV)
    args = parser.parse_args()

    return run_kmz_command(
        lambda: update_kmz(args.input, args.output, sensors_csv=args.sensors_csv),
        failure_prefix="KMZ normalization failed",
        success_lines=lambda summary: (
            f"Reference style: {summary['reference_style']}",
            f"Container names updated: {summary['container_name_count']}",
            f"Renamed placemarks: {summary['renamed_count']}",
            f"Restyled placemarks: {summary['styled_count']}",
            f"Description updates: {summary['description_count']}",
            "Parent placemarks present: " + ", ".join(summary["parent_present"]),
            "Parent placemarks missing: " + ", ".join(summary["parent_missing"]),
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
