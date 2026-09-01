#!/usr/bin/env python3
"""Create a sensor-and-block-only KMZ from the current IHV vineyard export."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Sequence
from pathlib import Path

from GIS.kmz.kmz_command import run_kmz_cli
from GIS.kmz.kmz_io import rewrite_kmz_tree
from GIS.kmz.kmz_placemark_normalization import (
    is_device_point_placemark,
    sanitize_kml_payload,
)
from GIS.kmz.kml_style_helpers import (
    collect_placemark_style_ids,
    collect_style_dependencies,
    prune_unused_styles,
)
from GIS.kmz.kml_tree_queries import (
    CONTAINER_TAGS,
    KML,
    has_polygon_geometry,
    iter_placemarks,
    referenced_archive_paths,
    require_document,
    visible_name,
)

GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = GIS_ROOT / "IHV-2026-06-24.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV-2026-06-24 sensors-blocks.kmz"
EXCLUDED_FOLDER_NAMES = {"Block Labels", "Markers", "Photos"}
PHOTO_RESOURCE_SUFFIXES = (".jpg", ".jpeg")


def is_excluded_folder(node: ET.Element) -> bool:
    """Return whether a folder is a photo, marker, or block-label presentation folder."""
    if node.tag != f"{KML}Folder":
        return False
    name = visible_name(node)
    return (
        name in EXCLUDED_FOLDER_NAMES or name.endswith(" Photos") or name.endswith(" Markers")
    )


def is_block_polygon_placemark(placemark: ET.Element) -> bool:
    """Return whether a placemark carries vineyard block polygon geometry."""
    return has_polygon_geometry(placemark)


def count_placemarks(node: ET.Element) -> int:
    """Count descendant placemarks below one node."""
    return sum(1 for _ in iter_placemarks(node))


def has_map_content(node: ET.Element) -> bool:
    """Return whether a container still has placemark or child-container content."""
    return any(child.tag in {f"{KML}Placemark", *CONTAINER_TAGS} for child in node)


def prune_container(node: ET.Element, summary: dict[str, int]) -> None:
    """Remove non-sensor and non-polygon map content from a KML container."""
    for child in list(node):
        if child.tag == f"{KML}Placemark":
            if is_block_polygon_placemark(child):
                summary["block_polygon_placemarks"] += 1
                continue
            if is_device_point_placemark(child):
                summary["sensor_placemarks"] += 1
                continue
            node.remove(child)
            summary["removed_placemarks"] += 1
            continue

        if child.tag not in CONTAINER_TAGS:
            continue

        if is_excluded_folder(child):
            node.remove(child)
            summary["removed_folders"] += 1
            summary["removed_placemarks"] += count_placemarks(child)
            continue

        prune_container(child, summary)
        if not has_map_content(child):
            node.remove(child)
            summary["removed_folders"] += int(child.tag == f"{KML}Folder")


def should_copy_resource(filename: str, referenced_paths: set[str]) -> bool:
    """Return whether a non-doc KMZ entry belongs in the pruned export."""
    normalized = filename.lower()
    if normalized.endswith(PHOTO_RESOURCE_SUFFIXES):
        return False
    return filename in referenced_paths


def prune_kml_tree(root: ET.Element) -> tuple[dict[str, int], set[str]]:
    """Prune a KML tree to sensor placemarks, block polygons, and used styles."""
    document = require_document(root)

    summary = {
        "sensor_placemarks": 0,
        "block_polygon_placemarks": 0,
        "removed_placemarks": 0,
        "removed_folders": 0,
        "removed_styles": 0,
        "copied_resources": 0,
        "omitted_resources": 0,
    }
    prune_container(document, summary)
    if summary["sensor_placemarks"] == 0:
        raise ValueError("No sensor placemarks found in source KMZ")
    if summary["block_polygon_placemarks"] == 0:
        raise ValueError("No block polygon placemarks found in source KMZ")

    required_style_ids = collect_style_dependencies(root, collect_placemark_style_ids(root))
    summary["removed_styles"] = prune_unused_styles(document, required_style_ids)
    referenced_paths = referenced_archive_paths(root)
    return summary, referenced_paths


def update_kmz(input_path: Path, output_path: Path) -> dict[str, int]:
    """Write a pruned KMZ containing only sensor placemarks and block polygons."""
    summary: dict[str, int] = {}
    referenced_paths: set[str] = set()

    def update_tree(root: ET.Element) -> dict[str, int]:
        """Prune the KML tree and expose resource references to the copy filter."""
        nonlocal referenced_paths, summary
        summary, referenced_paths = prune_kml_tree(root)
        return summary

    def copy_resource(info: zipfile.ZipInfo) -> bool:
        """Keep only non-photo resources that the pruned document still references."""
        should_copy = should_copy_resource(info.filename, referenced_paths)
        summary["copied_resources" if should_copy else "omitted_resources"] += 1
        return should_copy

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
        input_transform=sanitize_kml_payload,
        copy_entry=copy_resource,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the sensor/block KMZ export CLI.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        A process-style exit code.
    """
    return run_kmz_cli(
        update_kmz,
        default_input=DEFAULT_INPUT,
        default_output=DEFAULT_OUTPUT,
        failure_prefix="Sensor/block KMZ export failed",
        success_lines=lambda summary, output_path: (
            f"Sensor placemarks: {summary['sensor_placemarks']}",
            f"Block polygon placemarks: {summary['block_polygon_placemarks']}",
            f"Removed placemarks: {summary['removed_placemarks']}",
            f"Removed folders: {summary['removed_folders']}",
            f"Removed styles: {summary['removed_styles']}",
            f"Copied resources: {summary['copied_resources']}",
            f"Omitted resources: {summary['omitted_resources']}",
            f"Wrote {output_path}",
        ),
        description=__doc__,
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
