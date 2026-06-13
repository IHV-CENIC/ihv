"""Regression tests for the large sensor-label KMZ export helper."""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from pathlib import Path

from GIS.kmz.create_sensor_label_kmz import (
    DEFAULT_INPUT,
    DEFAULT_OUTPUT,
    DEFAULT_SENSORS_CSV,
    update_kmz,
)
from GIS.kmz.kml_tree_helpers import label_style_scale, set_label_style_scale
from tests.kmz_test_support import (
    KML_NS,
    REPO_ROOT,
    kmz_namelist,
    read_kmz_root,
    write_kmz_doc,
)

SAMPLE_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>IHV</name>
    <Style id="sensor-normal">
      <IconStyle><Icon><href>files/sensor.png</href></Icon></IconStyle>
      <LabelStyle><scale>0.6</scale></LabelStyle>
    </Style>
    <Style id="sensor-highlight">
      <IconStyle><Icon><href>files/sensor.png</href></Icon></IconStyle>
      <LabelStyle><scale>0.8</scale></LabelStyle>
    </Style>
    <StyleMap id="sensor-map">
      <Pair><key>normal</key><styleUrl>#sensor-normal</styleUrl></Pair>
      <Pair><key>highlight</key><styleUrl>#sensor-highlight</styleUrl></Pair>
    </StyleMap>
    <Placemark>
      <name>SE0X-LS-4</name>
      <styleUrl>#sensor-map</styleUrl>
      <description>EUID=a84041d8ec5dcd94</description>
      <Point><coordinates>-122.0,38.0,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>SE0X-LS-4 Sensor 1</name>
      <styleUrl>#sensor-map</styleUrl>
      <description>EUID=a84041d8ec5dcd94</description>
      <Point><coordinates>-122.1,38.1,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>EM500-CO2-915M-5</name>
      <styleUrl>#sensor-map</styleUrl>
      <description>EUID=24e124126f426180</description>
      <Point><coordinates>-122.2,38.2,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>PHOTO block F</name>
      <styleUrl>#sensor-map</styleUrl>
      <description><![CDATA[<img src="files/photo.jpg">]]></description>
      <Point><coordinates>-122.3,38.3,0</coordinates></Point>
    </Placemark>
  </Document>
</kml>
"""


def write_sensor_csv(path: Path) -> None:
    """Write the sensor rows used by the label exporter regression."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["Device Name", "Block", "Label", "Slope", "Fix", "euid"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "Device Name": "SE0X-LS-4",
                "Block": "B North",
                "Label": "Soil Sensor (Quad) - B North",
                "Slope": "downslope",
                "Fix": "RtkFix",
                "euid": "a84041d8ec5dcd94",
            }
        )
        writer.writerow(
            {
                "Device Name": "SE0X-LS-4 Sensor 1",
                "Block": "B North",
                "Label": "Soil Sensor (Quad) - B North Sensor 1",
                "Slope": "downslope",
                "Fix": "DGPS",
                "euid": "a84041d8ec5dcd94",
            }
        )
        writer.writerow(
            {
                "Device Name": "EM500-CO2-915M-5",
                "Block": "B North",
                "Label": "CO2 Sensor - B North",
                "Slope": "upslope",
                "Fix": "RtkFix",
                "euid": "24e124126f426180",
            }
        )


def style_scale(root: ET.Element, style_id: str) -> str:
    """Return one style selector's LabelStyle scale text."""
    scale = root.findtext(
        f".//kml:Style[@id='{style_id}']/kml:LabelStyle/kml:scale",
        namespaces=KML_NS,
    )
    assert scale is not None
    return scale


def first_pair_style_id(root: ET.Element, style_map_id: str) -> str:
    """Return the normal style ID referenced by a StyleMap."""
    style_url = root.findtext(
        f".//kml:StyleMap[@id='{style_map_id}']/kml:Pair/kml:styleUrl",
        namespaces=KML_NS,
    )
    assert style_url is not None
    return style_url.lstrip("#")


def placemark_by_name(root: ET.Element, name: str) -> ET.Element:
    """Return one placemark by visible name."""
    placemark = root.find(f".//kml:Placemark[kml:name='{name}']", KML_NS)
    assert placemark is not None
    return placemark


def test_default_paths_track_current_kmz_and_sensor_sheet() -> None:
    """Keep the label export pointed at the current checked-in GIS assets."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"
    assert DEFAULT_OUTPUT == REPO_ROOT / "GIS" / "IHV 2026-05-26 sensor-labels.kmz"
    assert DEFAULT_SENSORS_CSV == REPO_ROOT / "GIS" / "IHV Sensors.csv"


def test_label_style_scale_helper_defaults_and_creates_scale() -> None:
    """Share label-scale parsing and mutation across KMZ style helpers."""
    style = ET.fromstring(
        """<Style xmlns="http://www.opengis.net/kml/2.2"><IconStyle /></Style>"""
    )

    assert label_style_scale(style) == 1.0

    set_label_style_scale(style, 1.5)

    assert style.findtext("kml:LabelStyle/kml:scale", namespaces=KML_NS) == "1.5"
    assert label_style_scale(style) == 1.5


def test_update_kmz_uses_csv_labels_and_hides_quad_child_labels(
    tmp_path: Path,
) -> None:
    """Apply larger CSV labels to sensors and no-label styles to quad child sensors."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"
    sensors_csv = tmp_path / "sensors.csv"
    write_sensor_csv(sensors_csv)
    write_kmz_doc(input_path, SAMPLE_KML, {"files/photo.jpg": b"photo"})

    summary = update_kmz(input_path, output_path, sensors_csv=sensors_csv)

    assert summary == {
        "sensor_placemarks": 3,
        "renamed_sensor_placemarks": 2,
        "hidden_child_labels": 1,
        "large_label_style_refs": 2,
        "hidden_label_style_refs": 1,
    }

    assert "files/photo.jpg" in kmz_namelist(output_path)
    root = read_kmz_root(output_path)

    parent = placemark_by_name(root, "Soil Sensor (Quad) - B North (Downslope)")
    co2 = placemark_by_name(root, "CO2 Sensor - B North (Upslope)")
    child = placemark_by_name(root, "SE0X-LS-4 Sensor 1")

    for placemark in (parent, co2):
        style_map_id = placemark.findtext("kml:styleUrl", namespaces=KML_NS).lstrip("#")
        normal_style_id = first_pair_style_id(root, style_map_id)
        assert style_scale(root, normal_style_id) == "0.9"

    child_style_map_id = child.findtext("kml:styleUrl", namespaces=KML_NS).lstrip("#")
    child_normal_style_id = first_pair_style_id(root, child_style_map_id)
    assert style_scale(root, child_normal_style_id) == "0"
    assert root.find(".//kml:Placemark[kml:name='PHOTO block F']", KML_NS) is not None
