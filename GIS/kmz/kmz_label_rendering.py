"""KML rendering helpers for vineyard block-label placemarks.

The shared KML namespace is owned by :mod:`GIS.kmz.kml_tree_queries`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from GIS.kmz.kmz_label_styles import LabelEntry, LineLabelEntry, style_for_entry
from GIS.kmz.kml_tree_mutations import (
    remove_kml_descendants_by_name,
    set_child_text,
)
from GIS.kmz.kml_tree_queries import KML as _KML

LABEL_FOLDER_NAME = "Block Labels"


def remove_existing_label_folder(container: ET.Element) -> None:
    """Remove any existing ``Block Labels`` folders recursively."""
    remove_kml_descendants_by_name(container, "Folder", LABEL_FOLDER_NAME)


def add_block_label_folder(container: ET.Element, labels: list[LabelEntry]) -> None:
    """Append the generated ``Block Labels`` folder and its placemarks."""
    folder = ET.SubElement(container, f"{_KML}Folder")
    set_child_text(folder, "name", LABEL_FOLDER_NAME)

    for entry in labels:
        block_name = entry.block_name
        text = entry.text
        placemark = ET.SubElement(folder, f"{_KML}Placemark")
        set_child_text(placemark, "name", text)
        set_child_text(placemark, "styleUrl", f"#{style_for_entry(entry)}")
        set_child_text(placemark, "description", f"Block label for {block_name}")

        if isinstance(entry, LineLabelEntry):
            line = ET.SubElement(placemark, f"{_KML}LineString")
            set_child_text(line, "tessellate", "1")
            (lon1, lat1), (lon2, lat2) = entry.line_coords
            set_child_text(
                line,
                "coordinates",
                f"{lon1:.9f},{lat1:.9f},0 {lon2:.9f},{lat2:.9f},0",
            )
        else:
            lon, lat = entry.point
            point = ET.SubElement(placemark, f"{_KML}Point")
            set_child_text(point, "coordinates", f"{lon:.9f},{lat:.9f},0")


__all__ = [
    "LABEL_FOLDER_NAME",
    "add_block_label_folder",
    "remove_existing_label_folder",
]
