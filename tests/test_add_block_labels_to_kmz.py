"""Regression tests for the block-label KMZ helper script."""

from __future__ import annotations

import runpy
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from GIS.kmz.kmz_label_rendering import (
    LABEL_FOLDER_NAME,
    extract_manual_point_overrides,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "GIS" / "kmz" / "add_block_labels_to_kmz.py"))

DEFAULT_INPUT = SCRIPT_GLOBALS["DEFAULT_INPUT"]
update_kmz = SCRIPT_GLOBALS["update_kmz"]

KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}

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
    container = root.find("kml:Document", KML_NS)
    assert container is not None

    overrides = extract_manual_point_overrides(container)

    assert overrides == {"F": (-121.997, 38.006)}
    assert not root.findall(
        ".//kml:Placemark[kml:name='F Label Here']",
        KML_NS,
    )


def test_update_kmz_rebuilds_block_labels_and_consumes_manual_anchor(
    tmp_path: Path,
) -> None:
    """Rebuild the label folder and consume temporary manual anchor placemarks."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"

    with zipfile.ZipFile(input_path, "w") as archive:
        archive.writestr("doc.kml", SAMPLE_KML)
        archive.writestr("files/placeholder.txt", "ok")

    label_count = update_kmz(input_path, output_path)

    assert label_count == 1

    with zipfile.ZipFile(output_path) as archive:
        root = ET.fromstring(archive.read("doc.kml"))

    assert not root.findall(
        ".//kml:Placemark[kml:name='F Label Here']",
        KML_NS,
    )

    label_folders = root.findall(
        ".//kml:Folder[kml:name='Block Labels']",
        KML_NS,
    )
    assert len(label_folders) == 1

    folder = label_folders[0]
    folder_name = folder.findtext("kml:name", default="", namespaces=KML_NS)
    assert folder_name == LABEL_FOLDER_NAME

    label_placemarks = folder.findall("kml:Placemark", KML_NS)
    assert len(label_placemarks) == 1

    label = label_placemarks[0]
    assert label.findtext("kml:name", default="", namespaces=KML_NS) == "F"
    assert label.findtext("kml:styleUrl", default="", namespaces=KML_NS) == (
        "#BlockLabelStyle50Opaque"
    )
    assert label.findtext("kml:description", default="", namespaces=KML_NS) == (
        "Block label for F"
    )
    assert label.findtext(
        "kml:Point/kml:coordinates",
        default="",
        namespaces=KML_NS,
    ) == "-121.997000000,38.006000000,0"
