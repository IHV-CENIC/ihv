"""Regression tests for the KMZ photo-organization helper script."""

from __future__ import annotations

import xml.dom.minidom as minidom
from pathlib import Path

from gis.kmz.kml_text_helpers import is_photo_description
from gis.kmz.organize_ihv_kmz_photos import is_photo_placemark, update_kmz
from tests.support.kmz_test_support import read_kmz_dom, write_kmz_doc

SAMPLE_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>IHV</name>
    <Document>
      <name>Ca.kml</name>
      <Placemark>
        <name>Photo 1</name>
        <description>&lt;img src='files/photo.jpg'/&gt;</description>
        <Point><coordinates>-122.1,38.1,0</coordinates></Point>
      </Placemark>
      <Placemark>
        <name>Sensor Marker</name>
        <Point><coordinates>-122.2,38.2,0</coordinates></Point>
      </Placemark>
    </Document>
  </Document>
</kml>
"""


def first_text(node: minidom.Element, tag_name: str) -> str:
    """Return the first child text for a direct descendant tag in a DOM fragment."""
    element = node.getElementsByTagName(tag_name)[0]
    first_child = element.firstChild
    return getattr(first_child, "nodeValue", "") or ""


def test_update_kmz_groups_direct_photo_placemarks_into_block_folder(
    tmp_path: Path,
) -> None:
    """Move direct photo placemarks under a generated `<block> Photos` folder."""
    kmz_path = tmp_path / "sample.kmz"
    write_kmz_doc(kmz_path, SAMPLE_KML, {"files/photo.jpg": b"jpg"})

    exit_code = update_kmz(kmz_path, dry_run=False)

    assert exit_code == 0

    dom = read_kmz_dom(kmz_path)

    ca_document = next(
        document
        for document in dom.getElementsByTagName("Document")
        if first_text(document, "name") == "Ca.kml"
    )

    direct_placemark_names = [
        first_text(child, "name")
        for child in ca_document.childNodes
        if getattr(child, "tagName", None) == "Placemark"
    ]
    assert direct_placemark_names == ["Sensor Marker"]

    photo_folders = [
        child
        for child in ca_document.childNodes
        if getattr(child, "tagName", None) == "Folder"
        and first_text(child, "name") == "Ca Photos"
    ]
    assert len(photo_folders) == 1

    folder_photo_names = [
        first_text(placemark, "name")
        for placemark in photo_folders[0].getElementsByTagName("Placemark")
    ]
    assert folder_photo_names == ["Photo 1"]


def test_shared_photo_description_helper_keeps_kmz_scripts_aligned() -> None:
    """Keep photo-description detection aligned across the KMZ helper scripts."""
    photo_dom = minidom.parseString(
        """
        <Placemark>
          <name>Photo 1</name>
          <description>&lt;img src='files/photo.jpg'/&gt;</description>
        </Placemark>
        """
    ).documentElement
    sensor_dom = minidom.parseString(
        """
        <Placemark>
          <name>Sensor Marker</name>
          <description>Soil sensor near block Ca</description>
        </Placemark>
        """
    ).documentElement

    assert is_photo_description("<img src='files/photo.jpg'/>") is True
    assert is_photo_description("Soil sensor near block Ca") is False
    assert is_photo_placemark(photo_dom) is True
    assert is_photo_placemark(sensor_dom) is False
