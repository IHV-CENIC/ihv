"""Read polygon coordinate rings from KML elements."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from common.gis.kml_tree_queries import child_text, iter_kml_descendants
from common.gis.coordinate_parsing import parse_kml_coordinate_points


def coordinate_rings_from_element(element: ET.Element) -> list[list[tuple[float, float]]]:
    """Extract polygon-sized coordinate rings from a KML element subtree.

    Args:
        element: KML element whose descendants may contain ``coordinates`` nodes.

    Returns:
        Parsed ``(longitude, latitude)`` rings with at least three points. Malformed coordinate
        tokens are skipped by the shared coordinate parser.
    """
    rings: list[list[tuple[float, float]]] = []
    for child in element.iter():
        if not child.tag.lower().endswith("coordinates"):
            continue
        points = parse_kml_coordinate_points(child.text or "")
        if len(points) >= 3:
            rings.append(points)
    return rings


def polygon_outer_rings(placemark: ET.Element) -> list[list[tuple[float, float]]]:
    """Extract usable ``LinearRing`` coordinate sequences from one KML placemark.

    Args:
        placemark: KML placemark whose descendants may contain polygon rings.

    Returns:
        Parsed longitude/latitude rings containing at least three coordinates. Malformed
        coordinate tokens are ignored by the shared coordinate parser.
    """
    rings: list[list[tuple[float, float]]] = []
    for linear_ring in iter_kml_descendants(placemark, "LinearRing"):
        points = parse_kml_coordinate_points(child_text(linear_ring, "coordinates"))
        if len(points) >= 3:
            rings.append(points)
    return rings


__all__ = ["coordinate_rings_from_element", "polygon_outer_rings"]
