#!/usr/bin/env python3
"""Add centered vineyard block-label placemarks to an archived IHV KMZ export.

This archive-maintenance helper rebuilds the dedicated `Block Labels` folder inside a KMZ,
recomputing interior label positions from the polygon geometry and honoring any temporary
`<Block> Label Here` manual anchor placemarks that operators have dropped into the file.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from typing import TypeAlias
from pathlib import Path

from GIS.kmz.kmz_command import run_kmz_cli as _run_kmz_cli
from GIS.kmz.kmz_io import rewrite_kmz_tree
from GIS.kmz.kml_tree_mutations import (
    ensure_kml_child,
    set_child_text,
    remove_kml_elements_by_name,
)
from GIS.kmz.kml_tree_queries import (
    KML,
    child_text,
    iter_kml_children,
    iter_placemarks,
    visible_name,
    document_or_folder_container,
)
from GIS.kmz.kml_polygon_geometry import (
    coordinate_bounds,
    polygon_centroid,
    polygon_outer_rings,
    polygon_signed_area,
)
from GIS.kmz.kmz_label_geometry import (
    best_interior_point,
    line_endpoints_within_polygon,
    major_axis_unit,
)
from GIS.kmz.polygon_interior_search import nearest_inside_to_target
from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points

GIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = GIS_ROOT.parent
DEFAULT_INPUT = GIS_ROOT / "maps/IHV-2026-06-24.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "maps/IHV-2026-06-24.kmz"


_GX_NS_URI = "http://www.google.com/kml/ext/2.2"
_GX = f"{{{_GX_NS_URI}}}"

_LABEL_STYLE_ID = "BlockLabelStyle50Opaque"
_LABEL_STYLE_ID_SMALL = "BlockLabelStyle50OpaqueSmall"
_LABEL_STYLE_ID_LINE = "BlockLabelStyle50OpaqueLine"
_DEFAULT_LABEL_SCALE = 1.125
_SMALL_LABEL_SCALE = 0.95


@dataclass(frozen=True)
class _PointLabelEntry:
    """Block-label placemark rendered as a point."""

    block_name: str
    text: str
    scale: float
    point: tuple[float, float]

    @property
    def style_id(self) -> str:
        """Select the point style from this label's configured scale."""
        return _LABEL_STYLE_ID_SMALL if self.scale < _DEFAULT_LABEL_SCALE else _LABEL_STYLE_ID


@dataclass(frozen=True)
class _LineLabelEntry:
    """Block-label placemark rendered as an interior guide line."""

    block_name: str
    text: str
    line_coords: tuple[tuple[float, float], tuple[float, float]]

    @property
    def style_id(self) -> str:
        """Select the guide-line style for this label representation."""
        return _LABEL_STYLE_ID_LINE


_LabelEntry: TypeAlias = _PointLabelEntry | _LineLabelEntry


def _ensure_label_style(container: ET.Element) -> None:
    """Replace the block-label styles with the canonical style set for this helper."""
    for style in list(iter_kml_children(container, "Style")):
        if style.attrib.get("id") in {
            _LABEL_STYLE_ID,
            _LABEL_STYLE_ID_SMALL,
            _LABEL_STYLE_ID_LINE,
            "BlockLabelStyle50Opaque3x",
        }:
            container.remove(style)

    def add_style(style_id: str, scale: float, *, line_visible: bool) -> None:
        """Insert one canonical label style definition at the top of the document container."""
        style = ET.Element(f"{KML}Style", {"id": style_id})
        label_style = ensure_kml_child(style, "LabelStyle")
        set_child_text(label_style, "color", "7fffffff")
        set_child_text(label_style, "scale", f"{scale}")

        icon_style = ensure_kml_child(style, "IconStyle")
        set_child_text(icon_style, "scale", "0")

        line_style = ensure_kml_child(style, "LineStyle")
        set_child_text(
            line_style,
            "color",
            "7fffffff" if line_visible else "00ffffff",
        )
        set_child_text(line_style, "width", "2" if line_visible else "1")
        if line_visible:
            ET.SubElement(line_style, f"{_GX}labelVisibility").text = "1"

        poly_style = ensure_kml_child(style, "PolyStyle")
        set_child_text(poly_style, "color", "00ffffff")
        container.insert(0, style)

    add_style(_LABEL_STYLE_ID, _DEFAULT_LABEL_SCALE, line_visible=False)
    add_style(_LABEL_STYLE_ID_SMALL, _SMALL_LABEL_SCALE, line_visible=False)
    add_style(_LABEL_STYLE_ID_LINE, _DEFAULT_LABEL_SCALE, line_visible=True)


_BLOCK_SCALE_OVERRIDES = {
    "Cb": _SMALL_LABEL_SCALE,
    "Cc": _SMALL_LABEL_SCALE,
}
_LABEL_HERE_SUFFIX = " Label Here"
_CENTROID_ANCHOR_BLOCKS = {"B North", "B South", "Ca", "Cb", "Cc"}
_BLOCK_AXIS_STAGGER = {
    "Cb": 0.08,
    "Cc": -0.08,
}
_BLOCK_STACKED_LABELS = {
    "B North": ["B", "North"],
    "B South": ["B", "South"],
}
_BLOCK_STACKED_OFFSETS = [0.045, -0.045]
_ROTATED_LINE_LABEL_BLOCKS = {"Train Barn", "Triangle A"}


def _extract_manual_point_overrides(container: ET.Element) -> dict[str, tuple[float, float]]:
    """Collect and remove temporary ``<Block> Label Here`` anchor placemarks."""
    overrides: dict[str, tuple[float, float]] = {}

    def walk(parent: ET.Element) -> None:
        """Traverse descendants, capturing and deleting manual label-anchor placemarks."""
        for child in list(parent):
            if child.tag == f"{KML}Placemark":
                name = visible_name(child)
                if name.endswith(_LABEL_HERE_SUFFIX):
                    block_name = name[: -len(_LABEL_HERE_SUFFIX)].strip()
                    point = next(iter_kml_children(child, "Point"), None)
                    coordinates_text = (
                        child_text(point, "coordinates") if point is not None else ""
                    )
                    points = parse_kml_coordinate_points(coordinates_text)
                    if block_name and points:
                        overrides[block_name] = points[0]
                    parent.remove(child)
                continue

            walk(child)

    walk(container)
    return overrides


def _collect_block_labels(
    container: ET.Element,
    *,
    manual_point_overrides: dict[str, tuple[float, float]] | None = None,
) -> list[_LabelEntry]:
    """Generate block-label entries from polygon placemarks in a KML container."""
    overrides = manual_point_overrides or {}
    labels: list[_LabelEntry] = []
    for placemark in iter_placemarks(container):
        labels.extend(_labels_for_placemark(placemark, overrides))

    labels.sort(key=lambda item: item.block_name)
    return labels


def _labels_for_placemark(
    placemark: ET.Element,
    manual_point_overrides: dict[str, tuple[float, float]],
) -> Sequence[_LabelEntry]:
    """Plan the complete label representation for one polygon placemark."""
    rings = polygon_outer_rings(placemark)
    block_name = visible_name(placemark)
    if not rings or not block_name:
        return []

    ring = max(rings, key=lambda points: abs(polygon_signed_area(points)))
    lon, lat = _label_anchor(block_name, ring, manual_point_overrides)
    text = block_name
    scale = _BLOCK_SCALE_OVERRIDES.get(block_name, _DEFAULT_LABEL_SCALE)

    line_label = _rotated_line_label(block_name, text, ring, lon, lat)
    if line_label is not None:
        return [line_label]
    if block_name in _BLOCK_STACKED_LABELS:
        return _stacked_point_labels(block_name, scale, ring, lon, lat)
    return [
        _PointLabelEntry(
            block_name=block_name,
            text=text,
            scale=scale,
            point=(lon, lat),
        )
    ]


def _label_anchor(
    block_name: str,
    ring: list[tuple[float, float]],
    manual_point_overrides: dict[str, tuple[float, float]],
) -> tuple[float, float]:
    """Resolve automatic, block-specific, and manual anchor policy in precedence order."""
    lon, lat = best_interior_point(ring)
    if block_name in _CENTROID_ANCHOR_BLOCKS:
        centroid = polygon_centroid(ring)
        if centroid is not None:
            lon, lat = nearest_inside_to_target(ring, centroid[0], centroid[1])

    if block_name in _BLOCK_AXIS_STAGGER:
        ux, uy, span = major_axis_unit(ring)
        delta = _BLOCK_AXIS_STAGGER[block_name] * span
        lon, lat = nearest_inside_to_target(ring, lon + ux * delta, lat + uy * delta)

    if block_name in manual_point_overrides:
        override_lon, override_lat = manual_point_overrides[block_name]
        lon, lat = nearest_inside_to_target(ring, override_lon, override_lat)
    return lon, lat


def _rotated_line_label(
    block_name: str,
    text: str,
    ring: list[tuple[float, float]],
    lon: float,
    lat: float,
) -> _LineLabelEntry | None:
    """Build a rotated line label when the block and geometry support one."""
    if block_name not in _ROTATED_LINE_LABEL_BLOCKS:
        return None
    line_coords = line_endpoints_within_polygon(ring, lon, lat)
    if line_coords is None:
        return None
    return _LineLabelEntry(
        block_name=block_name,
        text=text,
        line_coords=line_coords,
    )


def _stacked_point_labels(
    block_name: str,
    scale: float,
    ring: list[tuple[float, float]],
    lon: float,
    lat: float,
) -> list[_PointLabelEntry]:
    """Build the vertically offset point labels configured for one block."""
    _, min_lat, _, max_lat = coordinate_bounds(ring)
    span_lat = max_lat - min_lat
    labels: list[_PointLabelEntry] = []
    for index, part in enumerate(_BLOCK_STACKED_LABELS[block_name]):
        offset_factor = (
            _BLOCK_STACKED_OFFSETS[index] if index < len(_BLOCK_STACKED_OFFSETS) else 0.0
        )
        point = nearest_inside_to_target(ring, lon, lat + offset_factor * span_lat)
        labels.append(
            _PointLabelEntry(
                block_name=block_name,
                text=part,
                scale=scale,
                point=point,
            )
        )
    return labels


_LABEL_FOLDER_NAME = "Block Labels"


def _add_block_label_folder(container: ET.Element, labels: list[_LabelEntry]) -> None:
    """Append the generated ``Block Labels`` folder and its placemarks."""
    folder = ET.SubElement(container, f"{KML}Folder")
    set_child_text(folder, "name", _LABEL_FOLDER_NAME)

    for entry in labels:
        block_name = entry.block_name
        text = entry.text
        placemark = ET.SubElement(folder, f"{KML}Placemark")
        set_child_text(placemark, "name", text)
        set_child_text(placemark, "styleUrl", f"#{entry.style_id}")
        set_child_text(placemark, "description", f"Block label for {block_name}")

        if isinstance(entry, _LineLabelEntry):
            line = ET.SubElement(placemark, f"{KML}LineString")
            set_child_text(line, "tessellate", "1")
            (lon1, lat1), (lon2, lat2) = entry.line_coords
            set_child_text(
                line,
                "coordinates",
                f"{lon1:.9f},{lat1:.9f},0 {lon2:.9f},{lat2:.9f},0",
            )
        else:
            lon, lat = entry.point
            point = ET.SubElement(placemark, f"{KML}Point")
            set_child_text(point, "coordinates", f"{lon:.9f},{lat:.9f},0")


def update_kmz(input_path: Path, output_path: Path) -> int:
    """Rewrite a KMZ with a refreshed block-label folder.

    Args:
        input_path: Source KMZ to read.
        output_path: Destination KMZ to rewrite.

    Returns:
        The number of generated label placemarks.
    """

    def update_tree(root: ET.Element) -> int:
        """Inject block labels into the parsed KML tree."""
        container = document_or_folder_container(root)

        manual_point_overrides = _extract_manual_point_overrides(container)
        labels = _collect_block_labels(
            container,
            manual_point_overrides=manual_point_overrides,
        )
        remove_kml_elements_by_name(
            container,
            "Folder",
            _LABEL_FOLDER_NAME,
            scope="descendants",
        )
        _ensure_label_style(container)
        _add_block_label_folder(container, labels)

        return len(labels)

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
    )


main = partial(
    _run_kmz_cli,
    update_kmz,
    default_input=DEFAULT_INPUT,
    default_output=DEFAULT_OUTPUT,
    failure_prefix="Block label update failed",
    success_lines=lambda count, _output_path: (f"Added block labels: {count}",),
    description=__doc__,
    failure_to_stderr=False,
)


__all__ = ["update_kmz", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
