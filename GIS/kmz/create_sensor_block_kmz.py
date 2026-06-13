#!/usr/bin/env python3
"""Create a sensor-and-block-only KMZ from the current IHV vineyard export."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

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
from GIS.kmz.kml_tree_helpers import (  # noqa: E402
    CONTAINER_TAGS,
    KML,
    KML_NS,
    collect_placemark_style_ids,
    collect_style_dependencies,
    prune_unused_styles,
    referenced_archive_paths,
    visible_name,
)

GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = GIS_ROOT / "IHV 2026-05-26.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV 2026-05-26 sensors-blocks.kmz"
EXCLUDED_FOLDER_NAMES = {"Block Labels", "Markers", "Photos"}
PHOTO_RESOURCE_SUFFIXES = (".jpg", ".jpeg")


def is_excluded_folder(node: ET.Element) -> bool:
    """Return whether a folder is a photo, marker, or block-label presentation folder."""
    if node.tag != f"{KML}Folder":
        return False
    name = visible_name(node)
    return (
        name in EXCLUDED_FOLDER_NAMES
        or name.endswith(" Photos")
        or name.endswith(" Markers")
    )


def is_block_polygon_placemark(placemark: ET.Element) -> bool:
    """Return whether a placemark carries vineyard block polygon geometry."""
    return placemark.find(".//kml:Polygon", KML_NS) is not None


def count_placemarks(node: ET.Element) -> int:
    """Count descendant placemarks below one node."""
    return len(node.findall(".//kml:Placemark", KML_NS))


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


def prune_kml(kml_payload: bytes) -> tuple[bytes, dict[str, int], set[str]]:
    """Prune raw KML bytes to sensor placemarks, block polygons, and used styles."""
    root = ET.fromstring(sanitize_kml_payload(kml_payload))
    document = root.find("kml:Document", KML_NS)
    if document is None:
        raise ValueError("doc.kml has no Document element")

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
    updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    return updated_kml, summary, referenced_paths


def update_kmz(input_path: Path, output_path: Path) -> dict[str, int]:
    """Write a pruned KMZ containing only sensor placemarks and block polygons."""
    summary: dict[str, int] = {}
    referenced_paths: set[str] = set()

    def update_doc(kml_payload: bytes) -> tuple[bytes, dict[str, int]]:
        """Prune the KML document and expose resource references to the copy filter."""
        nonlocal referenced_paths, summary
        updated_kml, summary, referenced_paths = prune_kml(kml_payload)
        return updated_kml, summary

    def copy_resource(info: zipfile.ZipInfo) -> bool:
        """Keep only non-photo resources that the pruned document still references."""
        should_copy = should_copy_resource(info.filename, referenced_paths)
        summary["copied_resources" if should_copy else "omitted_resources"] += 1
        return should_copy

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
        copy_entry=copy_resource,
    )


def main() -> int:
    """Run the sensor/block KMZ export CLI and return a process-style exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    try:
        summary = update_kmz(args.input, args.output)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"Sensor/block KMZ export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Sensor placemarks: {summary['sensor_placemarks']}")
    print(f"Block polygon placemarks: {summary['block_polygon_placemarks']}")
    print(f"Removed placemarks: {summary['removed_placemarks']}")
    print(f"Removed folders: {summary['removed_folders']}")
    print(f"Removed styles: {summary['removed_styles']}")
    print(f"Copied resources: {summary['copied_resources']}")
    print(f"Omitted resources: {summary['omitted_resources']}")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
