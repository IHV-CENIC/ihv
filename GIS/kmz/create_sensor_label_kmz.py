#!/usr/bin/env python3
"""Create an IHV KMZ variant with larger, CSV-driven sensor labels."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Literal

try:
    from GIS.kmz.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from GIS/kmz.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from GIS.kmz.kmz_io import rewrite_kmz_doc  # noqa: E402
from GIS.kmz.kmz_placemark_normalization import (  # noqa: E402
    is_device_point_placemark,
    sanitize_kml_payload,
)
from GIS.kmz.kmz_sensor_description import load_sensor_rows  # noqa: E402
from GIS.kmz.kml_tree_helpers import (  # noqa: E402
    KML,
    KML_NS,
    clone_style_selector_node,
    label_style_scale,
    placemark_style_id,
    set_label_style_scale,
    set_placemark_name,
    set_placemark_style_id,
    unique_style_id,
)
from GIS.scripts.se0x_names import normalize_kmz_name, se0x_sensor_number  # noqa: E402
from GIS.scripts.text_normalization import (  # noqa: E402
    normalize_optional_text,
    normalize_text,
)

GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = GIS_ROOT / "IHV 2026-05-26.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV 2026-05-26 sensor-labels.kmz"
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
    cache: dict[tuple[str, StyleMode], str],
) -> str:
    """Clone one style selector for a sensor label mode and return the clone ID."""
    cache_key = (source_id, mode)
    if cache_key in cache:
        return cache[cache_key]

    new_id = unique_style_id(root, f"sensor_label_{mode}", source_id)
    cache[cache_key] = new_id

    def apply_label_scale(selector: ET.Element) -> None:
        """Apply the requested label scale to cloned Style selectors."""
        if selector.tag == f"{KML}Style":
            apply_sensor_label_scale(selector, mode=mode)

    def remap_dependency(dependency_id: str) -> str:
        """Clone a dependency referenced by the style selector being labeled."""
        return clone_style_selector(
            root=root,
            source_id=dependency_id,
            mode=mode,
            cache=cache,
        )

    cloned = clone_style_selector_node(
        source_root=root,
        source_id=source_id,
        clone_id=new_id,
        map_dependency=remap_dependency,
        transform=apply_label_scale,
    )
    if cloned is None:
        cache[cache_key] = source_id
        return source_id

    return new_id


def sensor_display_label(
    normalized_name: str,
    sensor_row: dict[str, str] | None,
) -> str:
    """Build the visible label for one non-child sensor placemark."""
    row = sensor_row or {}
    label = normalize_text(row.get("Label")) or normalized_name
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
    style_cache: dict[tuple[str, StyleMode], str] = {}

    for placemark in root.findall(".//kml:Placemark", KML_NS):
        if not is_device_point_placemark(placemark):
            continue
        summary["sensor_placemarks"] += 1

        original_name = normalize_text(
            placemark.findtext("kml:name", default="", namespaces=KML_NS)
        )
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

    def update_doc(kml_payload: bytes) -> tuple[bytes, dict[str, int]]:
        """Relabel sensor placemarks and return updated KML bytes."""
        root = ET.fromstring(sanitize_kml_payload(kml_payload))
        summary = update_sensor_labels(root, sensor_rows=sensor_rows)
        updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        return updated_kml, summary

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
    )


def main() -> int:
    """Run the sensor-label KMZ export CLI and return a process-style exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--sensors-csv", type=Path, default=DEFAULT_SENSORS_CSV)
    args = parser.parse_args()

    try:
        summary = update_kmz(args.input, args.output, sensors_csv=args.sensors_csv)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"Sensor-label KMZ export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Sensor placemarks: {summary['sensor_placemarks']}")
    print(f"Renamed sensor placemarks: {summary['renamed_sensor_placemarks']}")
    print(f"Hidden child labels: {summary['hidden_child_labels']}")
    print(f"Large-label style refs: {summary['large_label_style_refs']}")
    print(f"Hidden-label style refs: {summary['hidden_label_style_refs']}")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
