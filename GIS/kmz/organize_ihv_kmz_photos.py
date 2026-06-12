#!/usr/bin/env python3
"""Group direct photo placemarks into per-block photo folders inside a KMZ.

This helper rewrites `doc.kml` in place so that photo placemarks found directly under each
block `Document` move into a dedicated `<block> Photos` folder, keeping the KMZ presentation
organized for field review.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from xml.dom import Node, minidom

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from GIS.kmz.kml_text_helpers import is_photo_description


def get_child_text(parent: Any, tag_name: str) -> str | None:
    """Return the concatenated text content for one direct child tag."""
    for child in parent.childNodes:
        if child.nodeType != Node.ELEMENT_NODE or getattr(child, "tagName", None) != tag_name:
            continue
        parts: list[str] = []
        for grandchild in child.childNodes:
            if grandchild.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE):
                parts.append(grandchild.data)
        return "".join(parts)
    return None


def iter_direct_children(parent: Any, tag_name: str | None = None):
    """Yield direct element children, optionally filtered by tag name."""
    for child in parent.childNodes:
        if child.nodeType != Node.ELEMENT_NODE:
            continue
        if tag_name is None or getattr(child, "tagName", None) == tag_name:
            yield child


def is_photo_placemark(node: Any) -> bool:
    """Return whether a placemark looks like an embedded photo placemark."""
    if getattr(node, "tagName", None) != "Placemark":
        return False
    description = get_child_text(node, "description")
    return is_photo_description(description)


def pop_node_with_leading_whitespace(parent: Any, node: Any) -> Any:
    """Remove a node and any adjacent leading indentation text from its parent."""
    previous = node.previousSibling
    if previous and previous.nodeType == Node.TEXT_NODE and not previous.data.strip():
        parent.removeChild(previous)
    return parent.removeChild(node)


def append_child_with_indent(parent: Any, child: Any, indent: str) -> None:
    """Append a child node while preserving the surrounding indentation style."""
    trailing_ws = parent.lastChild
    spacer = parent.ownerDocument.createTextNode(indent)
    if trailing_ws and trailing_ws.nodeType == Node.TEXT_NODE and not trailing_ws.data.strip():
        parent.insertBefore(spacer, trailing_ws)
        parent.insertBefore(child, trailing_ws)
        return
    parent.appendChild(spacer)
    parent.appendChild(child)


def ensure_photo_folder(document_node: Any, block_name: str) -> tuple[Any, bool]:
    """Return the per-block photo folder, creating it when needed."""
    target_name = f"{block_name} Photos"
    for folder in iter_direct_children(document_node, "Folder"):
        if get_child_text(folder, "name") == target_name:
            return folder, False

    dom = document_node.ownerDocument
    folder = dom.createElement("Folder")
    name_node = dom.createElement("name")
    name_node.appendChild(dom.createTextNode(target_name))
    folder.appendChild(dom.createTextNode("\n\t\t\t"))
    folder.appendChild(name_node)
    folder.appendChild(dom.createTextNode("\n\t\t"))
    append_child_with_indent(document_node, folder, "\n\t\t")
    return folder, True


def organize_document_photos(document_node: Any) -> tuple[int, bool]:
    """Move direct photo placemarks in one block document into its photo folder."""
    document_name = get_child_text(document_node, "name")
    if not document_name or not document_name.endswith(".kml"):
        return 0, False

    block_name = document_name[:-4]
    photo_placemarks = [
        child
        for child in iter_direct_children(document_node, "Placemark")
        if is_photo_placemark(child)
    ]
    if not photo_placemarks:
        return 0, False

    folder, created = ensure_photo_folder(document_node, block_name)
    moved = 0
    for placemark in photo_placemarks:
        moved_node = pop_node_with_leading_whitespace(document_node, placemark)
        append_child_with_indent(folder, moved_node, "\n\t\t\t")
        moved += 1
    return moved, created


def update_kmz(kmz_path: Path, dry_run: bool) -> int:
    """Rewrite a KMZ so each block document groups direct photo placemarks.

    Args:
        kmz_path: KMZ file to scan and optionally rewrite in place.
        dry_run: When true, report the pending moves without writing back to disk.

    Returns:
        A process-style exit code.
    """
    with zipfile.ZipFile(kmz_path, "r") as archive:
        try:
            doc_kml = archive.read("doc.kml")
        except KeyError as exc:
            raise SystemExit(f"doc.kml not found in {kmz_path}") from exc

        dom = minidom.parseString(doc_kml)
        changes: list[tuple[str, int, bool]] = []
        for document_node in dom.getElementsByTagName("Document"):
            moved, created = organize_document_photos(document_node)
            if moved:
                name = get_child_text(document_node, "name")
                if name is None:
                    continue
                changes.append((name[:-4], moved, created))

        if not changes:
            print("No block photo folders needed changes.")
            return 0

        for block_name, moved, created in changes:
            action = "created" if created else "reused"
            print(f"{block_name}: moved {moved} photo placemark(s), {action} folder")

        if dry_run:
            print(f"Dry run only: {len(changes)} block(s) would be updated.")
            return 0

        updated_doc_kml = dom.toxml(encoding="UTF-8")
        with tempfile.NamedTemporaryFile(
            prefix=f"{kmz_path.stem}.",
            suffix=kmz_path.suffix,
            dir=kmz_path.parent,
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)

        with zipfile.ZipFile(kmz_path, "r") as source, zipfile.ZipFile(temp_path, "w") as dest:
            dest.comment = source.comment
            for info in source.infolist():
                if info.filename == "doc.kml":
                    payload = updated_doc_kml
                else:
                    payload = source.read(info.filename)
                copied = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                copied.comment = info.comment
                copied.compress_type = info.compress_type
                copied.create_system = info.create_system
                copied.create_version = info.create_version
                copied.extract_version = info.extract_version
                copied.flag_bits = info.flag_bits
                copied.internal_attr = info.internal_attr
                copied.external_attr = info.external_attr
                copied.extra = info.extra
                dest.writestr(copied, payload)

        temp_path.replace(kmz_path)
        print(f"Updated {kmz_path}")
        return 0


def parse_args() -> argparse.Namespace:
    """Build and parse the CLI arguments for the KMZ photo organizer."""
    parser = argparse.ArgumentParser(
        description="Group direct photo placemarks into '<block> Photos' folders inside a KMZ."
    )
    parser.add_argument("kmz_path", type=Path, help="Path to the KMZ file to update")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report changes without writing the KMZ",
    )
    return parser.parse_args()


def main() -> int:
    """Run the KMZ photo-organization CLI and return a process-style exit code."""
    args = parse_args()
    return update_kmz(args.kmz_path, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
