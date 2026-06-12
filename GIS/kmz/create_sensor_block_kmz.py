#!/usr/bin/env python3
"""Create a sensor-and-block-only KMZ from the current IHV vineyard export."""

from __future__ import annotations

import argparse
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from GIS.kmz.kmz_placemark_normalization import (
    is_device_point_placemark,
    sanitize_kml_payload,
)
from GIS.scripts.text_normalization import normalize_text

KML_NS_URI = "http://www.opengis.net/kml/2.2"
KML_NS = {"kml": KML_NS_URI}
KML = f"{{{KML_NS_URI}}}"
GIS_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = GIS_ROOT / "IHV 2026-05-26.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV 2026-05-26 sensors-blocks.kmz"
STYLE_SELECTOR_TAGS = {f"{KML}Style", f"{KML}StyleMap"}
CONTAINER_TAGS = {f"{KML}Document", f"{KML}Folder"}
EXCLUDED_FOLDER_NAMES = {"Block Labels", "Markers", "Photos"}
PHOTO_RESOURCE_SUFFIXES = (".jpg", ".jpeg")


def visible_name(node: ET.Element) -> str:
    """Return the normalized visible name for one KML node."""
    name_el = node.find("kml:name", KML_NS)
    return normalize_text(name_el.text if name_el is not None else "")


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


def collect_placemark_style_ids(root: ET.Element) -> set[str]:
    """Collect style IDs referenced directly by retained placemarks."""
    style_ids: set[str] = set()
    for placemark in root.findall(".//kml:Placemark", KML_NS):
        style_url = normalize_text(
            placemark.findtext("kml:styleUrl", default="", namespaces=KML_NS)
        )
        if style_url.startswith("#"):
            style_ids.add(style_url[1:])
    return style_ids


def collect_style_dependencies(root: ET.Element, style_ids: set[str]) -> set[str]:
    """Expand style IDs through retained StyleMap dependencies."""
    required = set(style_ids)
    changed = True
    while changed:
        changed = False
        for selector in root.iter():
            if selector.tag not in STYLE_SELECTOR_TAGS:
                continue
            if selector.attrib.get("id") not in required:
                continue
            for style_url in selector.findall(".//kml:styleUrl", KML_NS):
                text = normalize_text(style_url.text)
                if text.startswith("#") and text[1:] not in required:
                    required.add(text[1:])
                    changed = True
    return required


def prune_unused_styles(node: ET.Element, required_style_ids: set[str]) -> int:
    """Remove unused style selectors from a pruned KML tree."""
    removed = 0
    for child in list(node):
        if child.tag in STYLE_SELECTOR_TAGS:
            style_id = child.attrib.get("id")
            if style_id and style_id not in required_style_ids:
                node.remove(child)
                removed += 1
            continue
        if child.tag in CONTAINER_TAGS:
            removed += prune_unused_styles(child, required_style_ids)
    return removed


def referenced_archive_paths(root: ET.Element) -> set[str]:
    """Return relative KMZ archive paths still referenced by the pruned KML."""
    paths: set[str] = set()
    for href in root.findall(".//kml:href", KML_NS):
        value = normalize_text(href.text)
        if not value or "://" in value or value.startswith("#"):
            continue
        paths.add(value)
    return paths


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
    with zipfile.ZipFile(input_path) as source:
        try:
            kml_payload = source.read("doc.kml")
        except KeyError as exc:
            raise ValueError(f"{input_path} does not contain doc.kml") from exc

        updated_kml, summary, referenced_paths = prune_kml(kml_payload)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output_path.parent, delete=False) as tmp_handle:
            temp_path = Path(tmp_handle.name)

        try:
            with zipfile.ZipFile(temp_path, "w") as target:
                for info in source.infolist():
                    if info.filename == "doc.kml":
                        target.writestr(info, updated_kml)
                        continue
                    if should_copy_resource(info.filename, referenced_paths):
                        target.writestr(info, source.read(info.filename))
                        summary["copied_resources"] += 1
                    else:
                        summary["omitted_resources"] += 1
            temp_path.replace(output_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()

    return summary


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
