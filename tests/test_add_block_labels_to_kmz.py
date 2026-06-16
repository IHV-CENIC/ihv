"""Regression tests for the block-label KMZ helper script."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from GIS.kmz.add_block_labels_to_kmz import DEFAULT_INPUT, update_kmz
from GIS.kmz.kmz_label_placement import extract_manual_point_overrides
from GIS.kmz.kmz_label_styles import LABEL_STYLE_ID
from GIS.kmz.kml_tree_helpers import (
    child_text,
    find_kml_child_by_name,
    iter_kml_children,
    iter_placemarks,
    placemark_style_url,
    require_document,
    visible_name,
)
from tests.kmz_test_support import REPO_ROOT, read_kmz_root, write_kmz_doc

SAMPLE_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>IHV</name>
    <Folder>
      <name>Block Labels</name>
      <Placemark>
        <name>Old Label</name>
        <Point><coordinates>-122.9,38.9,0</coordinates></Point>
      </Placemark>
    </Folder>
    <Placemark>
      <name>F</name>
      <Polygon>
        <outerBoundaryIs>
          <LinearRing>
            <coordinates>
              -122.0000,38.0000,0 -121.9900,38.0000,0 -121.9900,38.0100,0
              -122.0000,38.0100,0 -122.0000,38.0000,0
            </coordinates>
          </LinearRing>
        </outerBoundaryIs>
      </Polygon>
    </Placemark>
    <Placemark>
      <name>F Label Here</name>
      <Point><coordinates>-121.997000000,38.006000000,0</coordinates></Point>
    </Placemark>
  </Document>
</kml>
"""


def test_default_input_tracks_current_canonical_kmz() -> None:
    """Keep the promoted helper pointed at the current checked-in KMZ export."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"


def test_extract_manual_point_overrides_removes_anchor_placemark() -> None:
    """Manual label anchors should be consumed before regenerated labels are written."""
    root = ET.fromstring(SAMPLE_KML)
    container = require_document(root)

    overrides = extract_manual_point_overrides(container)

    assert overrides == {"F": (-121.997, 38.006)}
    assert all(
        visible_name(placemark) != "F Label Here"
        for placemark in iter_placemarks(root)
    )


def test_update_kmz_rebuilds_block_labels_and_consumes_manual_anchor(
    tmp_path: Path,
) -> None:
    """Rebuild the label folder and consume temporary manual anchor placemarks."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"
    write_kmz_doc(input_path, SAMPLE_KML, {"files/placeholder.txt": "ok"})

    label_count = update_kmz(input_path, output_path)

    assert label_count == 1

    root = read_kmz_root(output_path)

    assert all(
        visible_name(placemark) != "F Label Here"
        for placemark in iter_placemarks(root)
    )

    container = require_document(root)
    folder = find_kml_child_by_name(container, "Folder", "Block Labels")
    assert folder is not None
    assert visible_name(folder) == "Block Labels"

    label_placemarks = list(iter_kml_children(folder, "Placemark"))
    assert len(label_placemarks) == 1

    label = label_placemarks[0]
    assert visible_name(label) == "F"
    assert placemark_style_url(label) == f"#{LABEL_STYLE_ID}"
    assert child_text(label, "description") == "Block label for F"
    point = next(iter_kml_children(label, "Point"), None)
    assert point is not None
    assert child_text(point, "coordinates") == "-121.997000000,38.006000000,0"
