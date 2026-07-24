"""Block-label placement policy for vineyard KMZ labels."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from GIS.kmz.kml_polygon_geometry import (
    nearest_inside_to_target,
    polygon_bounds,
    polygon_centroid,
    polygon_outer_rings,
    polygon_signed_area,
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
from GIS.kmz.kml_tree_helpers import (
    KML,
    child_text,
    iter_kml_children,
    iter_placemarks,
    visible_name,
)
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
        rings = polygon_outer_rings(placemark)
        if not rings:
            continue

        block_name = visible_name(placemark)
        if not block_name:
            continue

        ring = max(rings, key=lambda pts: abs(polygon_signed_area(pts)))
        lon, lat = best_interior_point(ring)

        if block_name in CENTROID_ANCHOR_BLOCKS:
            centroid = polygon_centroid(ring)
            if centroid is not None:
                lon, lat = nearest_inside_to_target(ring, centroid[0], centroid[1])

        if block_name in BLOCK_AXIS_STAGGER:
            ux, uy, span = major_axis_unit(ring)
            delta = BLOCK_AXIS_STAGGER[block_name] * span
            lon, lat = nearest_inside_to_target(ring, lon + ux * delta, lat + uy * delta)

        if block_name in overrides:
            override_lon, override_lat = overrides[block_name]
            lon, lat = nearest_inside_to_target(ring, override_lon, override_lat)

        text = BLOCK_TEXT_OVERRIDES.get(block_name, block_name)
        scale = BLOCK_SCALE_OVERRIDES.get(block_name, DEFAULT_LABEL_SCALE)

        if block_name in ROTATED_LINE_LABEL_BLOCKS:
            line_coords = line_endpoints_within_polygon(ring, lon, lat)
            if line_coords is not None:
                line_entry = LineLabelEntry(
                    block_name=block_name,
                    text=text,
                    scale=scale,
                    line_coords=line_coords,
                )
                labels.append(line_entry)
                continue

        if block_name in BLOCK_STACKED_LABELS:
            _, _, min_lat, max_lat = polygon_bounds(ring)
            span_lat = max_lat - min_lat
            parts = BLOCK_STACKED_LABELS[block_name]
            for index, part in enumerate(parts):
                offset_factor = (
                    BLOCK_STACKED_OFFSETS[index] if index < len(BLOCK_STACKED_OFFSETS) else 0.0
                )
                point_lon, point_lat = nearest_inside_to_target(
                    ring,
                    lon,
                    lat + offset_factor * span_lat,
                )
                stacked_point_entry = PointLabelEntry(
                    block_name=block_name,
                    text=part,
                    scale=scale,
                    point=(point_lon, point_lat),
                )
                labels.append(stacked_point_entry)
            continue

        point_entry = PointLabelEntry(
            block_name=block_name,
            text=text,
            scale=scale,
            point=(lon, lat),
        )
        labels.append(point_entry)

    labels.sort(key=lambda item: item.block_name)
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
