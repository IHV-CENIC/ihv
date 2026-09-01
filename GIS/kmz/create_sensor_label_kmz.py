#!/usr/bin/env python3
"""Create an IHV KMZ variant with larger, CSV-driven sensor labels."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from GIS.kmz.kmz_command import run_kmz_cli
from GIS.kmz.kmz_io import rewrite_kmz_tree
from GIS.kmz.kmz_placemark_normalization import (
    is_device_point_placemark,
    sanitize_kml_payload,
)
from GIS.kmz.kmz_sensor_description import load_sensor_rows
from GIS.kmz.kml_style_helpers import (
    clone_style_selector_tree,
    label_style_scale,
    set_label_style_scale,
    unique_style_id,
)
from GIS.kmz.kml_tree_mutations import set_placemark_name, set_placemark_style_id
from GIS.kmz.kml_tree_queries import (
    KML,
    iter_placemarks,
    placemark_style_id,
    visible_name,
)
from GIS.scripts.se0x_names import normalize_kmz_name, se0x_sensor_number
from GIS.scripts.text_normalization import normalize_optional_text
from scripts.text_values import collapsed_text as _collapsed_text

GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = GIS_ROOT / "IHV-2026-06-24.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV-2026-06-24 sensor-labels.kmz"
DEFAULT_SENSORS_CSV = GIS_ROOT / "IHV Sensors.csv"
LABEL_SCALE_MULTIPLIER = 1.5
StyleMode = Literal["large", "hidden"]


def apply_sensor_label_scale(style: ET.Element, *, mode: StyleMode) -> None:
    """Set the label scale on a cloned Style selector."""
    if mode == "hidden":
        set_label_style_scale(style, 0)
        return

    set_label_style_scale(style, label_style_scale(style) * LABEL_SCALE_MULTIPLIER)


def clone_style_selector(
    *,
    root: ET.Element,
    source_id: str,
    mode: StyleMode,
    cache: dict[StyleMode, dict[str, str]],
) -> str:
    """Clone one style selector for a sensor label mode and return the clone ID."""
    mode_cache = cache.setdefault(mode, {})

    def apply_label_scale(selector: ET.Element) -> None:
        """Apply the requested label scale to cloned Style selectors."""
        if selector.tag == f"{KML}Style":
            apply_sensor_label_scale(selector, mode=mode)

    return clone_style_selector_tree(
        source_root=root,
        source_id=source_id,
        clone_id_for=lambda style_id: unique_style_id(
            root,
            f"sensor_label_{mode}",
            style_id,
        ),
        cache=mode_cache,
        transform=apply_label_scale,
    )


def sensor_display_label(
    normalized_name: str,
    sensor_row: dict[str, str] | None,
) -> str:
    """Build the visible label for one non-child sensor placemark."""
    row = sensor_row or {}
    label = _collapsed_text(row.get("Label")) or normalized_name
    slope = normalize_optional_text(row.get("Slope"))
    if slope:
        return f"{label} ({slope.title()})"
    return label


def update_sensor_labels(
    root: ET.Element,
    *,
    sensor_rows: dict[str, dict[str, str]],
) -> dict[str, int]:
    """Apply CSV-driven names and sensor label styles to a parsed KML tree."""
    summary = {
        "sensor_placemarks": 0,
        "renamed_sensor_placemarks": 0,
        "hidden_child_labels": 0,
        "large_label_style_refs": 0,
        "hidden_label_style_refs": 0,
    }
    style_cache: dict[StyleMode, dict[str, str]] = {}

    for placemark in iter_placemarks(root):
        if not is_device_point_placemark(placemark):
            continue
        summary["sensor_placemarks"] += 1

        original_name = visible_name(placemark)
        normalized_name = normalize_kmz_name(original_name)
        row = sensor_rows.get(normalized_name.upper())
        source_style_id = placemark_style_id(placemark)
        child_sensor_number = se0x_sensor_number(normalized_name)
        if child_sensor_number is not None:
            summary["hidden_child_labels"] += 1
            if source_style_id is not None:
                hidden_style_id = clone_style_selector(
                    root=root,
                    source_id=source_style_id,
                    mode="hidden",
                    cache=style_cache,
                )
                set_placemark_style_id(placemark, hidden_style_id)
                summary["hidden_label_style_refs"] += 1
            continue

        display_label = sensor_display_label(normalized_name, row)
        if display_label != original_name:
            set_placemark_name(placemark, display_label)
            summary["renamed_sensor_placemarks"] += 1

        if source_style_id is not None:
            large_style_id = clone_style_selector(
                root=root,
                source_id=source_style_id,
                mode="large",
                cache=style_cache,
            )
            set_placemark_style_id(placemark, large_style_id)
            summary["large_label_style_refs"] += 1

    return summary


def update_kmz(
    input_path: Path,
    output_path: Path,
    *,
    sensors_csv: Path,
) -> dict[str, int]:
    """Write a KMZ with larger sensor labels sourced from the sensor CSV."""
    sensor_rows = load_sensor_rows(sensors_csv)

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=lambda root: update_sensor_labels(root, sensor_rows=sensor_rows),
        input_transform=sanitize_kml_payload,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the sensor-label KMZ export CLI.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        A process-style exit code.
    """
    return run_kmz_cli(
        update_kmz,
        default_input=DEFAULT_INPUT,
        default_output=DEFAULT_OUTPUT,
        failure_prefix="Sensor-label KMZ export failed",
        success_lines=lambda summary, output_path: (
            f"Sensor placemarks: {summary['sensor_placemarks']}",
            f"Renamed sensor placemarks: {summary['renamed_sensor_placemarks']}",
            f"Hidden child labels: {summary['hidden_child_labels']}",
            f"Large-label style refs: {summary['large_label_style_refs']}",
            f"Hidden-label style refs: {summary['hidden_label_style_refs']}",
            f"Wrote {output_path}",
        ),
        description=__doc__,
        configure_parser=lambda parser: parser.add_argument(
            "--sensors-csv",
            type=Path,
            default=DEFAULT_SENSORS_CSV,
        ),
        operation_kwargs=lambda args: {"sensors_csv": args.sensors_csv},
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
