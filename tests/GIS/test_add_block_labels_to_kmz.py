"""Regression tests for the block-label KMZ helper script."""

from __future__ import annotations

from pathlib import Path
import zipfile

import pytest

from GIS.kmz.add_block_labels_to_kmz import DEFAULT_INPUT, update_kmz
from GIS.kmz.kml_tree_queries import (
    child_text,
    find_kml_child_by_name,
    iter_kml_children,
    iter_placemarks,
    placemark_style_url,
    require_document,
    visible_name,
)
from tests.support.kmz_test_support import REPO_ROOT, read_kmz_root, write_kmz_doc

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


def test_default_input_tracks_archived_migration_snapshot() -> None:
    """Keep the archive helper pointed at the archived checked-in snapshot."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS/maps/IHV-2026-06-24.kmz"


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
        visible_name(placemark) != "F Label Here" for placemark in iter_placemarks(root)
    )

    container = require_document(root)
    folder = find_kml_child_by_name(container, "Folder", "Block Labels")
    assert folder is not None
    assert visible_name(folder) == "Block Labels"

    label_placemarks = list(iter_kml_children(folder, "Placemark"))
    assert len(label_placemarks) == 1

    label = label_placemarks[0]
    assert visible_name(label) == "F"
    assert placemark_style_url(label) == "#BlockLabelStyle50Opaque"
    assert child_text(label, "description") == "Block label for F"
    point = next(iter_kml_children(label, "Point"), None)
    assert point is not None
    assert child_text(point, "coordinates") == "-121.997000000,38.006000000,0"


@pytest.mark.parametrize(
    "block,count,style,geometry",
    [
        ("F", 1, "BlockLabelStyle50Opaque", "Point"),
        ("Ca", 1, "BlockLabelStyle50Opaque", "Point"),
        ("Cb", 1, "BlockLabelStyle50OpaqueSmall", "Point"),
        ("Cc", 1, "BlockLabelStyle50OpaqueSmall", "Point"),
        ("B North", 2, "BlockLabelStyle50Opaque", "Point"),
        ("B South", 2, "BlockLabelStyle50Opaque", "Point"),
        ("Train Barn", 1, "BlockLabelStyle50OpaqueLine", "LineString"),
        ("Triangle A", 1, "BlockLabelStyle50OpaqueLine", "LineString"),
    ],
)
def test_complete_update_preserves_label_representations_and_source(
    tmp_path: Path, block: str, count: int, style: str, geometry: str
) -> None:
    """Retain ordinary, small, stacked, and guide-line labels through complete rewriting."""
    source = tmp_path / "input.kmz"
    target = tmp_path / "output.kmz"
    document = SAMPLE_KML.replace("<name>F</name>", f"<name>{block}</name>").replace(
        "F Label Here", f"{block} Label Here"
    )
    write_kmz_doc(source, document, {"files/retained.txt": b"retained bytes"})
    before = source.read_bytes()
    assert update_kmz(source, target) == count
    assert source.read_bytes() == before
    folder = find_kml_child_by_name(
        require_document(read_kmz_root(target)), "Folder", "Block Labels"
    )
    assert folder is not None
    labels = list(iter_kml_children(folder, "Placemark"))
    assert len(labels) == count
    assert all(placemark_style_url(label) == f"#{style}" for label in labels)
    assert all(list(iter_kml_children(label, geometry)) for label in labels)
    with zipfile.ZipFile(target) as archive:
        assert archive.read("files/retained.txt") == b"retained bytes"
