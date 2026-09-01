#!/usr/bin/env python3
"""Reorganize KMZ presentation folders and optionally recolor placemark styles.

This helper promotes per-block `... Photos` and `... Markers` folders into shared top-level
presentation folders, remaps any moved style references, and can recolor icon/label styles to
bright green for quick visual review.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path

from GIS.kmz.kml_style_helpers import (
    clone_style_selector_tree,
    find_style_selector,
    sanitize_identifier,
)
from GIS.kmz.kml_tree_mutations import (
    ensure_kml_child,
    remove_kml_elements_by_name,
    set_child_text,
)
from GIS.kmz.kml_tree_queries import (
    KML,
    find_kml_child_by_name,
    iter_kml_children,
    iter_kml_descendants,
    require_document,
    style_url_id,
    visible_name,
)
from GIS.kmz.kmz_command import run_kmz_cli
from GIS.kmz.kmz_io import rewrite_kmz_tree

GIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = GIS_ROOT.parent
DEFAULT_INPUT = GIS_ROOT / "IHV-2026-06-24.kmz"
PHOTO_FOLDER_NAME = "Photos"
MARKER_FOLDER_NAME = "Markers"
FOLDER_SUFFIX_TO_TOP_LEVEL = {
    " Photos": PHOTO_FOLDER_NAME,
    " Markers": MARKER_FOLDER_NAME,
}
BRIGHT_GREEN = "ff00ff00"


def find_ihv_folder(document: ET.Element) -> ET.Element:
    """Return the top-level `IHV` folder inside the KMZ document."""
    folder = find_kml_child_by_name(document, "Folder", "IHV")
    if folder is not None:
        return folder
    raise ValueError("Could not find top-level IHV folder")


def ensure_top_level_folder(document: ET.Element, name: str) -> ET.Element:
    """Return a named top-level folder, creating it if needed."""
    existing = find_kml_child_by_name(document, "Folder", name)
    if existing is not None:
        return existing

    folder = ET.Element(f"{KML}Folder")
    set_child_text(folder, "name", name)

    block_labels = find_kml_child_by_name(document, "Folder", "Block Labels")
    children = list(document)
    insert_at = children.index(block_labels) if block_labels is not None else len(children)
    document.insert(insert_at, folder)
    return folder


def clone_style_selector(
    *,
    source_document: ET.Element,
    target_document: ET.Element,
    source_block_name: str,
    style_id: str,
    cache: dict[str, dict[str, str]],
) -> str:
    """Clone one style selector into the target document and return its new ID."""
    block_cache = cache.setdefault(source_block_name, {})

    def clone_id_for(source_id: str) -> str:
        """Build a target style ID for one moved block style selector."""
        new_id = (
            f"moved_{sanitize_identifier(source_block_name)}_{sanitize_identifier(source_id)}"
        )
        while find_style_selector(target_document, new_id) is not None:
            new_id += "_dup"
        return new_id

    return clone_style_selector_tree(
        source_root=source_document,
        target_parent=target_document,
        source_id=style_id,
        clone_id_for=clone_id_for,
        cache=block_cache,
    )


def remap_style_urls(
    *,
    folder: ET.Element,
    source_document: ET.Element,
    target_document: ET.Element,
    source_block_name: str,
    cache: dict[str, dict[str, str]],
) -> None:
    """Rewrite style URLs in a moved folder so they point at cloned top-level styles."""
    for style_url in iter_kml_descendants(folder, "styleUrl"):
        style_id = style_url_id(style_url.text)
        if style_id is None:
            continue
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
    cache: dict[str, dict[str, str]] = {}

    for block_document in iter_kml_children(ihv_folder, "Document"):
        block_name = visible_name(block_document)
        for child in list(block_document):
            if child.tag != f"{KML}Folder":
                continue
            folder_name = visible_name(child)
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
            remove_kml_elements_by_name(
                target_folders[destination_name],
                "Folder",
                folder_name,
                scope="children",
            )
            block_document.remove(child)
            target_folders[destination_name].append(child)
            moved_counts[destination_name] += 1

    return moved_counts


def recolor_styles_bright_green(document: ET.Element) -> int:
    """Recolor icon and label styles to bright green for visual review."""
    updated = 0
    for style in iter_kml_descendants(document, "Style"):
        icon_style = next(iter_kml_children(style, "IconStyle"), None)
        label_style = next(iter_kml_children(style, "LabelStyle"), None)
        if icon_style is None and label_style is None:
            continue
        if icon_style is not None:
            set_child_text(icon_style, "color", BRIGHT_GREEN)
        if label_style is None:
            label_style = ensure_kml_child(style, "LabelStyle")
        set_child_text(label_style, "color", BRIGHT_GREEN)
        updated += 1
    return updated


def update_kmz(
    *,
    input_path: Path,
    output_path: Path,
    recolor_bright_green: bool,
) -> dict[str, int]:
    """Rewrite a KMZ with reorganized presentation folders and optional recoloring."""

    def update_tree(root: ET.Element) -> dict[str, int]:
        """Reorganize folders and recolor styles in a parsed KML tree."""
        document = require_document(root)
        moved_counts = move_block_subfolders(document)
        recolored_styles = 0
        if recolor_bright_green:
            recolored_styles = recolor_styles_bright_green(document)

        return {
            "moved_photos": moved_counts[PHOTO_FOLDER_NAME],
            "moved_markers": moved_counts[MARKER_FOLDER_NAME],
            "recolored_styles": recolored_styles,
        }

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the KMZ presentation-rewrite CLI.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        A process-style exit code.
    """
    return run_kmz_cli(
        update_kmz,
        default_input=DEFAULT_INPUT,
        default_output=None,
        failure_prefix="KMZ presentation update failed",
        success_lines=lambda summary, _output_path: (
            f"Moved photo folders: {summary['moved_photos']}",
            f"Moved marker folders: {summary['moved_markers']}",
            f"Recolored styles: {summary['recolored_styles']}",
        ),
        description=__doc__,
        configure_parser=lambda parser: parser.add_argument(
            "--bright-green",
            action="store_true",
        ),
        operation_kwargs=lambda args: {"recolor_bright_green": args.bright_green},
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
