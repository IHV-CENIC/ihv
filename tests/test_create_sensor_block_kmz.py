"""Regression tests for the sensor/block-only KMZ export helper."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from GIS.kmz.create_sensor_block_kmz import (
    DEFAULT_INPUT,
    DEFAULT_OUTPUT,
    update_kmz,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}

SAMPLE_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>IHV</name>
    <Style id="polygon-style">
      <LineStyle><color>ff0000ff</color></LineStyle>
    </Style>
    <Style id="sensor-style">
      <IconStyle><Icon><href>files/sensor.png</href></Icon></IconStyle>
    </Style>
    <Style id="photo-style">
      <IconStyle><Icon><href>files/photo.jpg</href></Icon></IconStyle>
    </Style>
    <Folder>
      <name>IHV</name>
      <Document>
        <name>F</name>
        <Placemark>
          <name>F</name>
          <styleUrl>#polygon-style</styleUrl>
          <Polygon>
            <outerBoundaryIs>
              <LinearRing>
                <coordinates>
                  -122.0,38.0,0 -121.9,38.0,0 -121.9,38.1,0 -122.0,38.0,0
                </coordinates>
              </LinearRing>
            </outerBoundaryIs>
          </Polygon>
        </Placemark>
        <Placemark>
          <name>SE01-LS-1</name>
          <styleUrl>#sensor-style</styleUrl>
          <description>EUID=abc123</description>
          <Point><coordinates>-122.0,38.0,0</coordinates></Point>
        </Placemark>
        <Placemark>
          <name>PHOTO block F</name>
          <styleUrl>#photo-style</styleUrl>
          <description><![CDATA[<img src="files/photo.jpg">]]></description>
          <Point><coordinates>-122.1,38.1,0</coordinates></Point>
        </Placemark>
        <Placemark>
          <name>F label</name>
          <styleUrl>#BlockLabelStyle50Opaque</styleUrl>
          <Point><coordinates>-122.2,38.2,0</coordinates></Point>
        </Placemark>
        <Placemark>
          <name>Field marker</name>
          <Point><coordinates>-122.3,38.3,0</coordinates></Point>
        </Placemark>
        <Folder>
          <name>F Photos</name>
          <Placemark>
            <name>PHOTO nested</name>
            <Point><coordinates>-122.4,38.4,0</coordinates></Point>
          </Placemark>
        </Folder>
        <Folder>
          <name>F Markers</name>
          <Placemark>
            <name>Marker nested</name>
            <Point><coordinates>-122.5,38.5,0</coordinates></Point>
          </Placemark>
        </Folder>
      </Document>
    </Folder>
    <Folder>
      <name>Block Labels</name>
      <Placemark>
        <name>F</name>
        <Point><coordinates>-122.6,38.6,0</coordinates></Point>
      </Placemark>
    </Folder>
  </Document>
</kml>
"""


def test_default_paths_track_current_kmz_export() -> None:
    """Keep the sensor/block export pointed at the current checked-in KMZ."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"
    assert DEFAULT_OUTPUT == REPO_ROOT / "GIS" / "IHV 2026-05-26 sensors-blocks.kmz"


def test_update_kmz_keeps_only_sensors_polygons_and_referenced_resources(
    tmp_path: Path,
) -> None:
    """Prune photos, markers, block labels, unused styles, and unreferenced resources."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"
    with zipfile.ZipFile(input_path, "w") as archive:
        archive.writestr("doc.kml", SAMPLE_KML)
        archive.writestr("files/sensor.png", b"sensor icon")
        archive.writestr("files/photo.jpg", b"photo")

    summary = update_kmz(input_path, output_path)

    assert summary["sensor_placemarks"] == 1
    assert summary["block_polygon_placemarks"] == 1
    assert summary["removed_placemarks"] == 6
    assert summary["removed_folders"] == 3
    assert summary["copied_resources"] == 1
    assert summary["omitted_resources"] == 1

    with zipfile.ZipFile(output_path) as archive:
        assert archive.namelist() == ["doc.kml", "files/sensor.png"]
        root = ET.fromstring(archive.read("doc.kml"))

    placemark_names = [
        placemark.findtext("kml:name", default="", namespaces=KML_NS)
        for placemark in root.findall(".//kml:Placemark", KML_NS)
    ]
    assert placemark_names == ["F", "SE01-LS-1"]
    folder_names = [
        folder.findtext("kml:name", default="", namespaces=KML_NS)
        for folder in root.findall(".//kml:Folder", KML_NS)
    ]
    assert folder_names == ["IHV"]
    style_ids = {
        style.attrib["id"]
        for style in root.findall(".//kml:Style", KML_NS)
        if "id" in style.attrib
    }
    assert style_ids == {"polygon-style", "sensor-style"}
    assert not root.findall(".//kml:href[.='files/photo.jpg']", KML_NS)
