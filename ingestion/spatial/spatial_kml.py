"""Load typed vineyard and UgCS boundary polygons from KML and KMZ sources.

KML placemarks preserve their boundary category here so downstream sorting never has to infer
whether a polygon is a physical vineyard block or a UgCS mission envelope from its display
name. Direct KML files and KML members read from KMZ archives share one document parser and
malformed-input boundary. Generic coordinate-ring extraction remains owned by
:mod:`common.gis.kml_polygon_geometry`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from typing import BinaryIO

from common.gis.kml_polygon_geometry import coordinate_rings_from_element

Coordinate = tuple[float, float]
Polygon = Sequence[Coordinate]
BlockPolygons = Mapping[str, Sequence[Polygon]]
VINEYARD_BLOCK_BOUNDARY_TYPE = "vineyard_block"
UGCS_ROUTE_BOUNDARY_TYPE = "ugcs_route_boundary"


@dataclass(frozen=True)
class SpatialBoundaryPolygons:
    """Keep physical blocks and UgCS route envelopes in separate namespaces.

    Attributes:
        vineyard_blocks: Polygon rings keyed by canonical physical-block label.
        ugcs_route_boundaries: Polygon rings keyed by UgCS route-envelope label.
    """

    vineyard_blocks: BlockPolygons
    ugcs_route_boundaries: BlockPolygons

    @classmethod
    def vineyard_only(cls, block_polygons: BlockPolygons) -> "SpatialBoundaryPolygons":
        """Wrap caller-provided physical blocks without inventing route metadata."""

        return cls(vineyard_blocks=block_polygons, ugcs_route_boundaries={})


def parse_spatial_boundary_polygons(kml_source: str | Path) -> SpatialBoundaryPolygons:
    """Load separately typed boundary polygons from a KML directory, file, or KMZ archive.

    UgCS exports identify route placemarks through canonical ``boundary_type`` extended data,
    their ``ugcs-route-boundary`` style, or route metadata such as ``route_name``. Ordinary
    polygon placemarks remain vineyard blocks regardless of their human-readable names.

    Args:
        kml_source: Directory of KML files, one KML file, or one KMZ archive.

    Returns:
        Typed physical-block and UgCS-route polygon mappings. Missing paths and malformed KML
        produce empty categories or omit only the malformed source.
    """

    root = Path(kml_source)
    if not root.exists():
        return SpatialBoundaryPolygons({}, {})
    if root.is_file() and root.suffix.lower() == ".kmz":
        return _boundaries_from_kmz(root)
    if root.is_file() and root.suffix.lower() == ".kml":
        return _boundaries_from_kml_source(root, root)

    vineyard_blocks: dict[str, list[list[Coordinate]]] = {}
    ugcs_route_boundaries: dict[str, list[list[Coordinate]]] = {}
    for kml_file in sorted(root.glob("*.kml")):
        _merge_boundaries(
            vineyard_blocks,
            ugcs_route_boundaries,
            _boundaries_from_kml_source(kml_file, kml_file),
        )
    return SpatialBoundaryPolygons(vineyard_blocks, ugcs_route_boundaries)


def parse_kml_polygons(kml_source: str | Path) -> dict[str, list[list[Coordinate]]]:
    """Load only canonical vineyard-block polygons from a KML or KMZ source.

    This block-specific surface excludes UgCS route envelopes. Call
    :func:`parse_spatial_boundary_polygons` when both categories are required.
    """

    boundaries = parse_spatial_boundary_polygons(kml_source)
    return {
        str(block_id): [list(polygon) for polygon in polygons]
        for block_id, polygons in boundaries.vineyard_blocks.items()
    }


def _boundaries_from_kmz(kmz_file: Path) -> SpatialBoundaryPolygons:
    """Extract typed polygons from every KML document in one KMZ archive."""

    vineyard_blocks: dict[str, list[list[Coordinate]]] = {}
    ugcs_route_boundaries: dict[str, list[list[Coordinate]]] = {}
    try:
        with ZipFile(kmz_file) as archive:
            kml_names = sorted(
                name for name in archive.namelist() if name.lower().endswith(".kml")
            )
            for name in kml_names:
                _merge_boundaries(
                    vineyard_blocks,
                    ugcs_route_boundaries,
                    _boundaries_from_kml_source(BytesIO(archive.read(name)), kmz_file),
                )
    except (OSError, KeyError):
        return SpatialBoundaryPolygons({}, {})
    return SpatialBoundaryPolygons(vineyard_blocks, ugcs_route_boundaries)


def _boundaries_from_kml_source(
    source: Path | BinaryIO,
    source_path: Path,
) -> SpatialBoundaryPolygons:
    """Extract typed polygons from one file-backed or in-memory KML document.

    Args:
        source: Direct KML path or binary KML member stream.
        source_path: Stable path used for fallback boundary naming.

    Returns:
        Typed boundary polygons, or empty categories when the document is malformed.
    """

    try:
        tree = ET.parse(source)
    except ET.ParseError:
        return SpatialBoundaryPolygons({}, {})
    return _boundaries_from_tree(tree, source_path)


def _boundaries_from_tree(
    tree: ET.ElementTree[ET.Element],
    source_path: Path,
) -> SpatialBoundaryPolygons:
    """Classify polygon placemarks using their KML metadata rather than their names."""

    vineyard_blocks: dict[str, list[list[Coordinate]]] = {}
    ugcs_route_boundaries: dict[str, list[list[Coordinate]]] = {}
    fallback_name = _document_boundary_name(tree, source_path)
    found_polygon_placemark = False
    for placemark in tree.iter():
        if not placemark.tag.lower().endswith("placemark"):
            continue
        polygons = coordinate_rings_from_element(placemark)
        if not polygons:
            continue
        found_polygon_placemark = True
        boundary_name = _placemark_name(placemark) or fallback_name
        target = (
            ugcs_route_boundaries
            if _placemark_boundary_type(placemark) == UGCS_ROUTE_BOUNDARY_TYPE
            else vineyard_blocks
        )
        target.setdefault(boundary_name, []).extend(polygons)

    if not found_polygon_placemark:
        polygons = coordinate_rings_from_element(tree.getroot())
        if polygons:
            vineyard_blocks[fallback_name] = polygons
    return SpatialBoundaryPolygons(vineyard_blocks, ugcs_route_boundaries)


def _placemark_boundary_type(placemark: ET.Element) -> str:
    """Return the explicit category carried by one polygon placemark."""

    extended_values: dict[str, str] = {}
    for element in placemark.iter():
        if not element.tag.lower().endswith("data"):
            continue
        name = str(element.attrib.get("name") or "").strip().lower()
        value = next(
            (
                str(child.text or "").strip()
                for child in element
                if child.tag.lower().endswith("value")
            ),
            "",
        )
        if name and value:
            extended_values[name] = value
    explicit_type = extended_values.get("boundary_type", "").lower()
    if explicit_type in {VINEYARD_BLOCK_BOUNDARY_TYPE, UGCS_ROUTE_BOUNDARY_TYPE}:
        return explicit_type

    style_urls = [
        str(element.text or "").strip().lower()
        for element in placemark.iter()
        if element.tag.lower().endswith("styleurl")
    ]
    if any("ugcs-route-boundary" in value for value in style_urls):
        return UGCS_ROUTE_BOUNDARY_TYPE
    if extended_values.get("route_name") and extended_values.get("mission_name"):
        return UGCS_ROUTE_BOUNDARY_TYPE
    return VINEYARD_BLOCK_BOUNDARY_TYPE


def _document_boundary_name(tree: ET.ElementTree[ET.Element], source_path: Path) -> str:
    """Return the first human boundary label embedded in a KML tree."""

    for element in tree.iter():
        if not element.tag.lower().endswith("name"):
            continue
        name = str(element.text or "").strip()
        if not name:
            continue
        if name.lower().endswith(".kml"):
            name = name[:-4]
        return name
    return source_path.stem


def _placemark_name(placemark: ET.Element) -> str | None:
    """Return the direct child name for a KML placemark."""

    for child in placemark:
        if child.tag.lower().endswith("name"):
            return str(child.text or "").strip() or None
    return None


def _merge_boundaries(
    vineyard_blocks: dict[str, list[list[Coordinate]]],
    ugcs_route_boundaries: dict[str, list[list[Coordinate]]],
    incoming: SpatialBoundaryPolygons,
) -> None:
    """Append one parsed source to mutable category accumulators."""

    for boundary_id, polygons in incoming.vineyard_blocks.items():
        vineyard_blocks.setdefault(str(boundary_id), []).extend(
            [list(polygon) for polygon in polygons]
        )
    for boundary_id, polygons in incoming.ugcs_route_boundaries.items():
        ugcs_route_boundaries.setdefault(str(boundary_id), []).extend(
            [list(polygon) for polygon in polygons]
        )


__all__ = [
    "BlockPolygons",
    "Coordinate",
    "Polygon",
    "SpatialBoundaryPolygons",
    "UGCS_ROUTE_BOUNDARY_TYPE",
    "VINEYARD_BLOCK_BOUNDARY_TYPE",
    "parse_kml_polygons",
    "parse_spatial_boundary_polygons",
]
