"""Block-label placement policy for vineyard KMZ labels."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Sequence

from GIS.kmz.kml_polygon_geometry import (
    coordinate_bounds,
    polygon_centroid,
    polygon_outer_rings,
    polygon_signed_area,
)
from GIS.kmz.kml_tree_queries import (
    KML,
    child_text,
    iter_kml_children,
    iter_placemarks,
    visible_name,
)
from GIS.kmz.kmz_label_geometry import (
    best_interior_point,
    line_endpoints_within_polygon,
    major_axis_unit,
)
from GIS.kmz.kmz_label_styles import (
    DEFAULT_LABEL_SCALE,
    SMALL_LABEL_SCALE,
    LabelEntry,
    LineLabelEntry,
    PointLabelEntry,
)
from GIS.kmz.polygon_interior_search import nearest_inside_to_target
from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points

BLOCK_TEXT_OVERRIDES: dict[str, str] = {}
BLOCK_SCALE_OVERRIDES = {
    "Cb": SMALL_LABEL_SCALE,
    "Cc": SMALL_LABEL_SCALE,
}
LABEL_HERE_SUFFIX = " Label Here"
CENTROID_ANCHOR_BLOCKS = {"B North", "B South", "Ca", "Cb", "Cc"}
BLOCK_AXIS_STAGGER = {
    "Cb": 0.08,
    "Cc": -0.08,
}
BLOCK_STACKED_LABELS = {
    "B North": ["B", "North"],
    "B South": ["B", "South"],
}
BLOCK_STACKED_OFFSETS = [0.045, -0.045]
ROTATED_LINE_LABEL_BLOCKS = {"Train Barn", "Triangle A"}


def extract_manual_point_overrides(container: ET.Element) -> dict[str, tuple[float, float]]:
    """Collect and remove temporary ``<Block> Label Here`` anchor placemarks."""
    overrides: dict[str, tuple[float, float]] = {}

    def walk(parent: ET.Element) -> None:
        """Traverse descendants, capturing and deleting manual label-anchor placemarks."""
        for child in list(parent):
            if child.tag == f"{KML}Placemark":
                name = visible_name(child)
                if name.endswith(LABEL_HERE_SUFFIX):
                    block_name = name[: -len(LABEL_HERE_SUFFIX)].strip()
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


def collect_block_labels(
    container: ET.Element,
    *,
    manual_point_overrides: dict[str, tuple[float, float]] | None = None,
) -> list[LabelEntry]:
    """Generate block-label entries from polygon placemarks in a KML container."""
    overrides = manual_point_overrides or {}
    labels: list[LabelEntry] = []
    for placemark in iter_placemarks(container):
        labels.extend(_labels_for_placemark(placemark, overrides))

    labels.sort(key=lambda item: item.block_name)
    return labels


def _labels_for_placemark(
    placemark: ET.Element,
    manual_point_overrides: dict[str, tuple[float, float]],
) -> Sequence[LabelEntry]:
    """Plan the complete label representation for one polygon placemark."""
    rings = polygon_outer_rings(placemark)
    block_name = visible_name(placemark)
    if not rings or not block_name:
        return []

    ring = max(rings, key=lambda points: abs(polygon_signed_area(points)))
    lon, lat = _label_anchor(block_name, ring, manual_point_overrides)
    text = BLOCK_TEXT_OVERRIDES.get(block_name, block_name)
    scale = BLOCK_SCALE_OVERRIDES.get(block_name, DEFAULT_LABEL_SCALE)

    line_label = _rotated_line_label(block_name, text, scale, ring, lon, lat)
    if line_label is not None:
        return [line_label]
    if block_name in BLOCK_STACKED_LABELS:
        return _stacked_point_labels(block_name, scale, ring, lon, lat)
    return [
        PointLabelEntry(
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
    if block_name in CENTROID_ANCHOR_BLOCKS:
        centroid = polygon_centroid(ring)
        if centroid is not None:
            lon, lat = nearest_inside_to_target(ring, centroid[0], centroid[1])

    if block_name in BLOCK_AXIS_STAGGER:
        ux, uy, span = major_axis_unit(ring)
        delta = BLOCK_AXIS_STAGGER[block_name] * span
        lon, lat = nearest_inside_to_target(ring, lon + ux * delta, lat + uy * delta)

    if block_name in manual_point_overrides:
        override_lon, override_lat = manual_point_overrides[block_name]
        lon, lat = nearest_inside_to_target(ring, override_lon, override_lat)
    return lon, lat


def _rotated_line_label(
    block_name: str,
    text: str,
    scale: float,
    ring: list[tuple[float, float]],
    lon: float,
    lat: float,
) -> LineLabelEntry | None:
    """Build a rotated line label when the block and geometry support one."""
    if block_name not in ROTATED_LINE_LABEL_BLOCKS:
        return None
    line_coords = line_endpoints_within_polygon(ring, lon, lat)
    if line_coords is None:
        return None
    return LineLabelEntry(
        block_name=block_name,
        text=text,
        scale=scale,
        line_coords=line_coords,
    )


def _stacked_point_labels(
    block_name: str,
    scale: float,
    ring: list[tuple[float, float]],
    lon: float,
    lat: float,
) -> list[PointLabelEntry]:
    """Build the vertically offset point labels configured for one block."""
    _, min_lat, _, max_lat = coordinate_bounds(ring)
    span_lat = max_lat - min_lat
    labels: list[PointLabelEntry] = []
    for index, part in enumerate(BLOCK_STACKED_LABELS[block_name]):
        offset_factor = (
            BLOCK_STACKED_OFFSETS[index] if index < len(BLOCK_STACKED_OFFSETS) else 0.0
        )
        point = nearest_inside_to_target(ring, lon, lat + offset_factor * span_lat)
        labels.append(
            PointLabelEntry(
                block_name=block_name,
                text=part,
                scale=scale,
                point=point,
            )
        )
    return labels


__all__ = [
    "BLOCK_AXIS_STAGGER",
    "BLOCK_SCALE_OVERRIDES",
    "BLOCK_STACKED_LABELS",
    "BLOCK_STACKED_OFFSETS",
    "BLOCK_TEXT_OVERRIDES",
    "CENTROID_ANCHOR_BLOCKS",
    "LABEL_HERE_SUFFIX",
    "ROTATED_LINE_LABEL_BLOCKS",
    "collect_block_labels",
    "extract_manual_point_overrides",
]
