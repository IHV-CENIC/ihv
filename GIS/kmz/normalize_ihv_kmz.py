#!/usr/bin/env python3
"""Own complete archived-KMZ normalization with private name and style mutations.

Shared placemark roles distinguish device inclusion from style eligibility. Text,
geometry, descriptions, command handling, and atomic archive I/O keep their owners.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from functools import partial
from pathlib import Path
from typing import Any

from GIS.kmz.kmz_command import run_kmz_cli as _run_kmz_cli
from GIS.kmz.kmz_io import rewrite_kmz_tree
from GIS.kmz.kmz_placemark_roles import classify_placemark
from GIS.kmz.kml_text_helpers import clean_kml_text, sanitize_kml_payload
from GIS.kmz.kml_tree_mutations import set_child_text, set_placemark_name
from GIS.kmz.kml_tree_queries import (
    child_text,
    iter_kml_children,
    iter_kml_descendants,
    iter_placemarks,
    placemark_style_url,
    visible_name,
)
from GIS.scripts.se0x_names import normalize_kmz_name, se0x_parent_name
from common.values.text_values import collapsed_text as _collapsed_text
from GIS.kmz.kmz_sensor_description import (
    description_fields,
    load_sensor_rows,
    render_description,
)

GIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = GIS_ROOT.parent
DEFAULT_INPUT = GIS_ROOT / "IHV.kmz"
DEFAULT_SENSORS_CSV = GIS_ROOT / "data/IHV Sensors.csv"


REFERENCE_NAMES = {"SE0X-LS-2 SOIL 1", "SE0X-LS-2 SENSOR 1"}


def _formatted_description(
    normalized_name: str,
    raw_description: str,
    *,
    sensor_rows: dict[str, dict[str, str]],
) -> str:
    """Render the normalized placemark description for one device name."""
    sensor_row = sensor_rows.get(normalized_name.upper())
    return render_description(
        description_fields(
            name=normalized_name,
            raw_description=raw_description,
            sensor_row=sensor_row,
        )
    )


def _find_reference_style(root: ET.Element) -> str:
    """Find the reference SE0X style URL in the parsed KML tree."""
    for placemark in iter_placemarks(root):
        style = placemark_style_url(placemark)
        if visible_name(placemark).upper() in REFERENCE_NAMES and style:
            return style
    raise ValueError("Could not find reference SE0X-LS-2 Sensor 1 / SOIL 1 styleUrl")


def _normalize_container_names(root: ET.Element) -> int:
    """Strip ``.kml`` suffixes from visible Document and Folder names."""
    renamed_count = 0
    for tag_name in ("Document", "Folder"):
        for container in iter_kml_descendants(root, tag_name):
            if next(iter_kml_children(container, "name"), None) is None:
                continue
            original_name = visible_name(container)
            normalized_name = _collapsed_text(original_name)
            if normalized_name.lower().endswith(".kml"):
                normalized_name = normalized_name[:-4]
            if normalized_name != original_name:
                set_child_text(container, "name", normalized_name)
                renamed_count += 1
            else:
                set_child_text(container, "name", original_name)
    return renamed_count


def _normalize_device_placemarks(
    root: ET.Element,
    *,
    sensor_rows: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """Normalize device placemarks in a parsed KML tree and summarize the changes."""
    reference_style = _find_reference_style(root)
    renamed_count = 0
    styled_count = 0
    description_count = 0
    sensor_devices: set[str] = set()
    parent_devices: set[str] = set()

    for placemark in iter_placemarks(root):
        role = classify_placemark(placemark)
        if not role.style_target:
            continue

        if placemark_style_url(placemark) != reference_style:
            set_child_text(placemark, "styleUrl", reference_style)
            styled_count += 1
        else:
            set_child_text(placemark, "styleUrl", reference_style)

        if not role.device_point:
            continue

        if next(iter_kml_children(placemark, "name"), None) is None:
            continue
        original_name = visible_name(placemark)
        normalized = normalize_kmz_name(original_name)
        device_name = se0x_parent_name(normalized)

        if device_name is not None and normalized != original_name:
            set_placemark_name(placemark, normalized)
            renamed_count += 1
        else:
            set_placemark_name(
                placemark,
                original_name if device_name is None else normalized,
            )

        raw_description = child_text(placemark, "description")
        updated_description = _formatted_description(
            normalized,
            raw_description,
            sensor_rows=sensor_rows,
        )
        current_description = clean_kml_text(child_text(placemark, "description"))
        if current_description != clean_kml_text(updated_description):
            set_child_text(placemark, "description", updated_description)
            description_count += 1
        else:
            set_child_text(placemark, "description", updated_description)

        if device_name is not None:
            if "Sensor" in normalized:
                sensor_devices.add(device_name)
            else:
                parent_devices.add(device_name)

    return {
        "reference_style": reference_style,
        "renamed_count": renamed_count,
        "styled_count": styled_count,
        "description_count": description_count,
        "parent_present": sorted(parent_devices),
        "parent_missing": sorted(sensor_devices - parent_devices),
    }


def update_kmz(input_path: Path, output_path: Path, *, sensors_csv: Path) -> dict[str, Any]:
    """Normalize container names, device names, styles, and descriptions atomically.

    Args:
        input_path: Source KMZ archive, which can also be the destination.
        output_path: Archive destination. Preserve non-document resources.
        sensors_csv: Sensor sheet used to fill device description fields.

    Returns:
        Reference style, mutation counts, and present or missing parent devices.

    Raises:
        OSError: If a source read or archive write fails.
        ValueError: If the document or reference sensor style is missing.
        xml.etree.ElementTree.ParseError: If sanitized KML is malformed.
    """
    sensor_rows = load_sensor_rows(sensors_csv)

    def update_tree(root: ET.Element) -> dict[str, Any]:
        """Normalize device placemarks and descriptions inside a parsed KML tree."""
        container_name_count = _normalize_container_names(root)
        summary = _normalize_device_placemarks(root, sensor_rows=sensor_rows)
        summary["container_name_count"] = container_name_count
        return summary

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
        input_transform=sanitize_kml_payload,
        output_transform=sanitize_kml_payload,
    )


main = partial(
    _run_kmz_cli,
    update_kmz,
    default_input=DEFAULT_INPUT,
    default_output=DEFAULT_INPUT,
    failure_prefix="KMZ normalization failed",
    success_lines=lambda summary, _output_path: (
        f"Reference style: {summary['reference_style']}",
        f"Container names updated: {summary['container_name_count']}",
        f"Renamed placemarks: {summary['renamed_count']}",
        f"Restyled placemarks: {summary['styled_count']}",
        f"Description updates: {summary['description_count']}",
        "Parent placemarks present: " + ", ".join(summary["parent_present"]),
        "Parent placemarks missing: " + ", ".join(summary["parent_missing"]),
    ),
    configure_parser=lambda parser: parser.add_argument(
        "--sensors-csv",
        type=Path,
        default=DEFAULT_SENSORS_CSV,
    ),
    operation_kwargs=lambda args: {"sensors_csv": args.sensors_csv},
)


if __name__ == "__main__":
    raise SystemExit(main())
