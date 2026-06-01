"""Regression tests for the KMZ photo-organization helper script."""

from __future__ import annotations

import runpy
import xml.dom.minidom as minidom
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "organize_ihv_kmz_photos.py")
)
NORMALIZE_GLOBALS = runpy.run_path(str(REPO_ROOT / "scripts" / "normalize_ihv_kmz.py"))

is_photo_placemark = SCRIPT_GLOBALS["is_photo_placemark"]
normalize_has_photo_description = NORMALIZE_GLOBALS["has_photo_description"]
update_kmz = SCRIPT_GLOBALS["update_kmz"]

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

    with zipfile.ZipFile(kmz_path, "w") as archive:
        archive.writestr("doc.kml", SAMPLE_KML)
        archive.writestr("files/photo.jpg", b"jpg")

    exit_code = update_kmz(kmz_path, dry_run=False)

    assert exit_code == 0

    with zipfile.ZipFile(kmz_path) as archive:
        dom = minidom.parseString(archive.read("doc.kml"))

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

    assert normalize_has_photo_description("<img src='files/photo.jpg'/>") is True
    assert normalize_has_photo_description("Soil sensor near block Ca") is False
    assert is_photo_placemark(photo_dom) is True
    assert is_photo_placemark(sensor_dom) is False
