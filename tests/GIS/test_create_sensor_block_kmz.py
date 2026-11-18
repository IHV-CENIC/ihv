"""Regression tests for the sensor/block-only KMZ export helper."""

from __future__ import annotations

from pathlib import Path

from GIS.kmz import create_sensor_block_kmz as sensor_block_export
from GIS.kmz.create_sensor_block_kmz import (
    DEFAULT_INPUT,
    DEFAULT_OUTPUT,
    update_kmz,
)
from GIS.kmz.kml_tree_queries import (
    KML_NS,
    iter_kml_descendants,
    iter_placemarks,
    visible_name,
)
from tests.support.kmz_test_support import (
    REPO_ROOT,
    kmz_namelist,
    read_kmz_root,
    write_kmz_doc,
)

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
    """Keep the sensor/block export pointed at the archived checked-in snapshot."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS/maps/IHV-2026-06-24.kmz"
    assert DEFAULT_OUTPUT == REPO_ROOT / "GIS" / "IHV-2026-06-24 sensors-blocks.kmz"


def test_sensor_block_pruner_uses_shared_kml_queries_directly() -> None:
    """Keep retired local query forwarders out of the sensor/block export."""
    source = Path(sensor_block_export.__file__).read_text(encoding="utf-8")

    for retired_helper in (
        "is_block_polygon_placemark",
        "count_placemarks",
        "has_map_content",
    ):
        assert f"def {retired_helper}(" not in source

    assert "has_polygon_geometry(child)" in source
    assert "iter_placemarks(child)" in source


def test_update_kmz_keeps_only_sensors_polygons_and_referenced_resources(
    tmp_path: Path,
) -> None:
    """Prune photos, markers, block labels, unused styles, and unreferenced resources."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"
    write_kmz_doc(
        input_path,
        SAMPLE_KML,
        {
            "files/sensor.png": b"sensor icon",
            "files/photo.jpg": b"photo",
        },
    )

    summary = update_kmz(input_path, output_path)

    assert summary["sensor_placemarks"] == 1
    assert summary["block_polygon_placemarks"] == 1
    assert summary["removed_placemarks"] == 6
    assert summary["removed_folders"] == 3
    assert summary["copied_resources"] == 1
    assert summary["omitted_resources"] == 1

    assert kmz_namelist(output_path) == ["doc.kml", "files/sensor.png"]
    root = read_kmz_root(output_path)

    placemark_names = [visible_name(placemark) for placemark in iter_placemarks(root)]
    assert placemark_names == ["F", "SE01-LS-1"]
    folder_names = [visible_name(folder) for folder in iter_kml_descendants(root, "Folder")]
    assert folder_names == ["IHV"]
    style_ids = {
        style.attrib["id"]
        for style in iter_kml_descendants(root, "Style")
        if "id" in style.attrib
    }
    assert style_ids == {"polygon-style", "sensor-style"}
    assert not root.findall(".//kml:href[.='files/photo.jpg']", KML_NS)
