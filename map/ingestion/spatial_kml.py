"""Load vineyard block boundary polygons from KML and KMZ sources."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points

Coordinate = tuple[float, float]
Polygon = Sequence[Coordinate]
BlockPolygons = Mapping[str, Sequence[Polygon]]


def parse_kml_polygons(kml_dir: str | Path) -> dict[str, list[list[Coordinate]]]:
    """Load block boundary polygons from a KML directory, KML file, or KMZ archive."""

    root = Path(kml_dir)
    if not root.exists():
        return {}
    if root.is_file() and root.suffix.lower() == ".kmz":
        return _blocks_from_kmz(root)
    if root.is_file() and root.suffix.lower() == ".kml":
        block_id, polygons = _block_from_kml(root)
        return {block_id: polygons} if polygons else {}
    blocks: dict[str, list[list[Coordinate]]] = {}
    for kml_file in sorted(root.glob("*.kml")):
        block_id, polygons = _block_from_kml(kml_file)
        if polygons:
            blocks[block_id] = polygons
    return blocks


def _blocks_from_kmz(kmz_file: Path) -> dict[str, list[list[Coordinate]]]:
    """Extract block polygons from the first KML document in a KMZ archive."""

    try:
        with ZipFile(kmz_file) as archive:
            kml_names = sorted(
                name for name in archive.namelist() if name.lower().endswith(".kml")
            )
            if not kml_names:
                return {}
            return _blocks_from_kml_document(archive.read(kml_names[0]), kmz_file)
    except (OSError, KeyError):
        return {}


def _blocks_from_kml_document(
    payload: bytes,
    source_path: Path,
) -> dict[str, list[list[Coordinate]]]:
    """Extract named polygon placemarks from one KML document payload."""

    try:
        tree = ET.parse(BytesIO(payload))
    except ET.ParseError:
        return {}
    blocks: dict[str, list[list[Coordinate]]] = {}
    for placemark in tree.iter():
        if not placemark.tag.lower().endswith("placemark"):
            continue
        block_id = _placemark_name(placemark) or source_path.stem
        polygons = _polygons_from_element(placemark)
        if polygons:
            blocks.setdefault(block_id, []).extend(polygons)
    return blocks


def _block_from_kml(kml_file: Path) -> tuple[str, list[list[Coordinate]]]:
    """Extract a block label and polygon rings from one KML file."""

    try:
        tree = ET.parse(kml_file)
    except ET.ParseError:
        return kml_file.stem, []
    block_id = _block_id_from_kml(tree, kml_file)
    polygons = _polygons_from_element(tree.getroot())
    return block_id, polygons


def _block_id_from_kml(tree: ET.ElementTree, kml_file: Path) -> str:
    """Return the first human block label embedded in a KML tree."""

    for element in tree.iter():
        if not element.tag.lower().endswith("name"):
            continue
        name = (element.text or "").strip()
        if not name:
            continue
        if name.lower().endswith(".kml"):
            name = name[:-4]
        return name
    return kml_file.stem


def _placemark_name(placemark: ET.Element) -> str | None:
    """Return the direct child name for a KML placemark."""

    for child in placemark:
        if not child.tag.lower().endswith("name"):
            continue
        name = (child.text or "").strip()
        return name or None
    return None


def _polygons_from_element(element: ET.Element) -> list[list[Coordinate]]:
    """Extract KML coordinate rings large enough to represent polygon boundaries."""

    polygons: list[list[Coordinate]] = []
    for child in element.iter():
        if not child.tag.lower().endswith("coordinates"):
            continue
        points = parse_kml_coordinate_points(child.text or "")
        if len(points) >= 3:
            polygons.append(points)
    return polygons


__all__ = [
    "BlockPolygons",
    "Coordinate",
    "Polygon",
    "parse_kml_polygons",
]
