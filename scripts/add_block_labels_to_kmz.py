#!/usr/bin/env python3
"""Add centered vineyard block-label placemarks to the current IHV KMZ export.

This helper rebuilds the dedicated `Block Labels` folder inside the canonical vineyard KMZ,
recomputing interior label positions from the polygon geometry and honoring any temporary
`<Block> Label Here` manual anchor placemarks that operators have dropped into the file.
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

REPO_ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(REPO_ROOT))

if TYPE_CHECKING:
    from scripts.kmz_label_rendering import LabelEntry

from scripts.kmz_io import rewrite_kmz_doc
from scripts.kmz_label_geometry import (
    best_interior_point,
    line_endpoints_within_polygon,
    major_axis_unit,
    nearest_inside_to_target,
    polygon_bounds,
    polygon_centroid,
    polygon_signed_area,
)
from scripts.kmz_label_rendering import (
    KML_NS,
    DEFAULT_LABEL_SCALE,
    SMALL_LABEL_SCALE,
    PointLabelEntry,
    LineLabelEntry,
    add_block_label_folder,
    ensure_label_style,
    extract_manual_point_overrides,
    polygon_outer_rings,
    remove_existing_label_folder,
)
from scripts.text_normalization import normalize_text

DEFAULT_INPUT = REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"
DEFAULT_OUTPUT = REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"

BLOCK_TEXT_OVERRIDES: dict[str, str] = {}
BLOCK_SCALE_OVERRIDES = {
    "Cb": SMALL_LABEL_SCALE,
    "Cc": SMALL_LABEL_SCALE,
}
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


def collect_block_labels(
    container: ET.Element,
    *,
    manual_point_overrides: dict[str, tuple[float, float]] | None = None,
) -> list[LabelEntry]:
    """Generate block-label entries from polygon placemarks in a KML container."""
    overrides = manual_point_overrides or {}
    labels: list[LabelEntry] = []
    for placemark in container.findall(".//kml:Placemark", KML_NS):
        rings = polygon_outer_rings(placemark)
        if not rings:
            continue

        name_el = placemark.find("kml:name", KML_NS)
        block_name = normalize_text(name_el.text if name_el is not None else "")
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
                    BLOCK_STACKED_OFFSETS[index]
                    if index < len(BLOCK_STACKED_OFFSETS)
                    else 0.0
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


def update_kmz(input_path: Path, output_path: Path) -> int:
    """Rewrite a KMZ with a refreshed block-label folder.

    Args:
        input_path: Source KMZ to read.
        output_path: Destination KMZ to rewrite.

    Returns:
        The number of generated label placemarks.
    """

    def update_doc(kml_payload: bytes) -> tuple[bytes, int]:
        """Parse the KMZ payload, inject block labels, and return updated KML bytes."""
        root = ET.fromstring(kml_payload)

        container = root.find("kml:Document", KML_NS)
        if container is None:
            container = root.find("kml:Folder", KML_NS)
        if container is None:
            raise ValueError("doc.kml has no Document or Folder container")

        manual_point_overrides = extract_manual_point_overrides(
            container
        )
        labels = collect_block_labels(
            container,
            manual_point_overrides=manual_point_overrides,
        )
        remove_existing_label_folder(container)
        ensure_label_style(container)
        add_block_label_folder(container, labels)

        updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        return updated_kml, len(labels)

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
    )


def main() -> int:
    """Run the block-label KMZ rewrite CLI and return a process-style exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    try:
        count = update_kmz(args.input, args.output)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"Block label update failed: {exc}")
        return 1

    print(f"Added block labels: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
