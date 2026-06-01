#!/usr/bin/env python3
"""Reorganize KMZ presentation folders and optionally recolor placemark styles.

This helper promotes per-block `... Photos` and `... Markers` folders into shared top-level
presentation folders, remaps any moved style references, and can recolor icon/label styles to
bright green for quick visual review.
"""

from __future__ import annotations

import argparse
import copy
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

KML_NS_URI = "http://www.opengis.net/kml/2.2"
KML_NS = {"kml": KML_NS_URI}
KML = f"{{{KML_NS_URI}}}"

REPO_ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.kmz_io import rewrite_kmz_doc
from scripts.text_normalization import normalize_text

DEFAULT_INPUT = REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"
PHOTO_FOLDER_NAME = "Photos"
MARKER_FOLDER_NAME = "Markers"
FOLDER_SUFFIX_TO_TOP_LEVEL = {
    " Photos": PHOTO_FOLDER_NAME,
    " Markers": MARKER_FOLDER_NAME,
}
BRIGHT_GREEN = "ff00ff00"
ID_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_]+")


def find_document(root: ET.Element) -> ET.Element:
    """Return the top-level KML `Document` element."""
    document = root.find("kml:Document", KML_NS)
    if document is None:
        raise ValueError("doc.kml has no Document element")
    return document


def find_ihv_folder(document: ET.Element) -> ET.Element:
    """Return the top-level `IHV` folder inside the KMZ document."""
    for folder in document.findall("kml:Folder", KML_NS):
        name_el = folder.find("kml:name", KML_NS)
        if normalize_text(name_el.text if name_el is not None else "") == "IHV":
            return folder
    raise ValueError("Could not find top-level IHV folder")


def ensure_top_level_folder(document: ET.Element, name: str) -> ET.Element:
    """Return a named top-level folder, creating it if needed."""
    for folder in document.findall("kml:Folder", KML_NS):
        name_el = folder.find("kml:name", KML_NS)
        if normalize_text(name_el.text if name_el is not None else "") == name:
            return folder

    folder = ET.Element(f"{KML}Folder")
    ET.SubElement(folder, f"{KML}name").text = name

    insert_at = len(document)
    for index, child in enumerate(list(document)):
        if child.tag != f"{KML}Folder":
            continue
        child_name_el = child.find("kml:name", KML_NS)
        child_name = normalize_text(child_name_el.text if child_name_el is not None else "")
        if child_name == "Block Labels":
            insert_at = index
            break
    document.insert(insert_at, folder)
    return folder


def remove_direct_child_folders_by_name(parent: ET.Element, name: str) -> None:
    """Remove direct child folders with the given visible name."""
    for child in list(parent):
        if child.tag != f"{KML}Folder":
            continue
        name_el = child.find("kml:name", KML_NS)
        child_name = normalize_text(name_el.text if name_el is not None else "")
        if child_name == name:
            parent.remove(child)


def sanitize_identifier(value: str) -> str:
    """Normalize a style identifier fragment for reuse in a cloned style ID."""
    sanitized = ID_SANITIZE_RE.sub("_", value.strip("#"))
    sanitized = sanitized.strip("_")
    return sanitized or "style"


def find_style_selector(source_document: ET.Element, style_id: str) -> ET.Element | None:
    """Return a `Style` or `StyleMap` node by ID from one document tree."""
    for node in source_document.iter():
        if node.tag not in {f"{KML}Style", f"{KML}StyleMap"}:
            continue
        if node.attrib.get("id") == style_id:
            return node
    return None


def clone_style_selector(
    *,
    source_document: ET.Element,
    target_document: ET.Element,
    source_block_name: str,
    style_id: str,
    cache: dict[str, str],
) -> str:
    """Clone one style selector into the target document and return its new ID."""
    cache_key = f"{source_block_name}::{style_id}"
    if cache_key in cache:
        return cache[cache_key]

    selector = find_style_selector(source_document, style_id)
    if selector is None:
        cache[cache_key] = style_id
        return style_id

    cloned = copy.deepcopy(selector)
    new_id = f"moved_{sanitize_identifier(source_block_name)}_{sanitize_identifier(style_id)}"
    while find_style_selector(target_document, new_id) is not None:
        new_id += "_dup"
    cloned.attrib["id"] = new_id

    if cloned.tag == f"{KML}StyleMap":
        for style_url in cloned.findall(".//kml:Pair/kml:styleUrl", KML_NS):
            text = normalize_text(style_url.text)
            if not text.startswith("#"):
                continue
            dependency_id = text[1:]
            remapped = clone_style_selector(
                source_document=source_document,
                target_document=target_document,
                source_block_name=source_block_name,
                style_id=dependency_id,
                cache=cache,
            )
            style_url.text = f"#{remapped}"

    target_document.append(cloned)
    cache[cache_key] = new_id
    return new_id


def remap_style_urls(
    *,
    folder: ET.Element,
    source_document: ET.Element,
    target_document: ET.Element,
    source_block_name: str,
    cache: dict[str, str],
) -> None:
    """Rewrite style URLs in a moved folder so they point at cloned top-level styles."""
    for style_url in folder.findall(".//kml:styleUrl", KML_NS):
        text = normalize_text(style_url.text)
        if not text.startswith("#"):
            continue
        style_id = text[1:]
        remapped = clone_style_selector(
            source_document=source_document,
            target_document=target_document,
            source_block_name=source_block_name,
            style_id=style_id,
            cache=cache,
        )
        style_url.text = f"#{remapped}"


def folder_destination(name: str) -> str | None:
    """Return the shared top-level destination for one per-block folder name."""
    for suffix, top_level_name in FOLDER_SUFFIX_TO_TOP_LEVEL.items():
        if name.endswith(suffix):
            return top_level_name
    return None


def move_block_subfolders(document: ET.Element) -> dict[str, int]:
    """Promote per-block photo and marker folders into shared top-level folders."""
    ihv_folder = find_ihv_folder(document)
    target_folders = {
        PHOTO_FOLDER_NAME: ensure_top_level_folder(document, PHOTO_FOLDER_NAME),
        MARKER_FOLDER_NAME: ensure_top_level_folder(document, MARKER_FOLDER_NAME),
    }
    moved_counts = {PHOTO_FOLDER_NAME: 0, MARKER_FOLDER_NAME: 0}
    cache: dict[str, str] = {}

    for block_document in ihv_folder.findall("kml:Document", KML_NS):
        block_name_el = block_document.find("kml:name", KML_NS)
        block_name = normalize_text(block_name_el.text if block_name_el is not None else "")
        for child in list(block_document):
            if child.tag != f"{KML}Folder":
                continue
            folder_name_el = child.find("kml:name", KML_NS)
            folder_name = normalize_text(
                folder_name_el.text if folder_name_el is not None else ""
            )
            destination_name = folder_destination(folder_name)
            if destination_name is None:
                continue

            remap_style_urls(
                folder=child,
                source_document=block_document,
                target_document=document,
                source_block_name=block_name,
                cache=cache,
            )
            remove_direct_child_folders_by_name(target_folders[destination_name], folder_name)
            block_document.remove(child)
            target_folders[destination_name].append(child)
            moved_counts[destination_name] += 1

    return moved_counts


def ensure_color(parent: ET.Element, tag_name: str, color: str) -> None:
    """Set or create one color child element under a style node."""
    element = parent.find(f"kml:{tag_name}", KML_NS)
    if element is None:
        element = ET.SubElement(parent, f"{KML}{tag_name}")
    element.text = color


def recolor_styles_bright_green(document: ET.Element) -> int:
    """Recolor icon and label styles to bright green for visual review."""
    updated = 0
    for style in document.findall(".//kml:Style", KML_NS):
        icon_style = style.find("kml:IconStyle", KML_NS)
        label_style = style.find("kml:LabelStyle", KML_NS)
        if icon_style is None and label_style is None:
            continue
        if icon_style is not None:
            ensure_color(icon_style, "color", BRIGHT_GREEN)
        if label_style is None:
            label_style = ET.SubElement(style, f"{KML}LabelStyle")
        ensure_color(label_style, "color", BRIGHT_GREEN)
        updated += 1
    return updated


def update_kmz(
    *,
    input_path: Path,
    output_path: Path,
    recolor_bright_green: bool,
) -> dict[str, int]:
    """Rewrite a KMZ with reorganized presentation folders and optional recoloring."""
    def update_doc(kml_payload: bytes) -> tuple[bytes, dict[str, int]]:
        """Reorganize KMZ folders and optionally recolor styles, returning updated KML bytes."""
        root = ET.fromstring(kml_payload)
        document = find_document(root)
        moved_counts = move_block_subfolders(document)
        recolored_styles = 0
        if recolor_bright_green:
            recolored_styles = recolor_styles_bright_green(document)

        updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        return updated_kml, {
            "moved_photos": moved_counts[PHOTO_FOLDER_NAME],
            "moved_markers": moved_counts[MARKER_FOLDER_NAME],
            "recolored_styles": recolored_styles,
        }

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
    )


def main() -> int:
    """Run the KMZ presentation-rewrite CLI and return a process-style exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--bright-green", action="store_true")
    args = parser.parse_args()

    output_path = args.output or args.input

    try:
        summary = update_kmz(
            input_path=args.input,
            output_path=output_path,
            recolor_bright_green=args.bright_green,
        )
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"KMZ presentation update failed: {exc}", file=sys.stderr)
        return 1

    print(f"Moved photo folders: {summary['moved_photos']}")
    print(f"Moved marker folders: {summary['moved_markers']}")
    print(f"Recolored styles: {summary['recolored_styles']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
