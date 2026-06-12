"""Regression tests for the KMZ presentation reorganization helper script."""

from __future__ import annotations

import runpy
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "GIS" / "kmz" / "reorganize_kmz_presentation.py")
)

BRIGHT_GREEN = SCRIPT_GLOBALS["BRIGHT_GREEN"]
DEFAULT_INPUT = SCRIPT_GLOBALS["DEFAULT_INPUT"]
update_kmz = SCRIPT_GLOBALS["update_kmz"]

KML_NS = {"kml": "http://www.opengis.net/kml/2.2"}

SAMPLE_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>IHV</name>
    <Folder>
      <name>IHV</name>
      <Document>
        <name>Ca.kml</name>
        <Style id="photo-style">
          <IconStyle><color>ff0000ff</color></IconStyle>
        </Style>
        <Folder>
          <name>Ca Photos</name>
          <Placemark>
            <name>Photo 1</name>
            <styleUrl>#photo-style</styleUrl>
          </Placemark>
        </Folder>
        <Folder>
          <name>Ca Markers</name>
          <Placemark>
            <name>Marker 1</name>
            <styleUrl>#photo-style</styleUrl>
          </Placemark>
        </Folder>
      </Document>
    </Folder>
  </Document>
</kml>
"""


def test_default_input_tracks_current_canonical_kmz() -> None:
    """Keep the promoted presentation helper pointed at the current checked-in KMZ."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS" / "IHV 2026-05-26.kmz"


def test_update_kmz_moves_block_folders_and_recolors_styles(tmp_path: Path) -> None:
    """Promote block photo/marker folders and recolor cloned styles when requested."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"

    with zipfile.ZipFile(input_path, "w") as archive:
        archive.writestr("doc.kml", SAMPLE_KML)

    summary = update_kmz(
        input_path=input_path,
        output_path=output_path,
        recolor_bright_green=True,
    )

    assert summary == {
        "moved_photos": 1,
        "moved_markers": 1,
        "recolored_styles": 2,
    }

    with zipfile.ZipFile(output_path) as archive:
        root = ET.fromstring(archive.read("doc.kml"))

    top_document = root.find("kml:Document", KML_NS)
    assert top_document is not None

    photos_folder = top_document.find("kml:Folder[kml:name='Photos']", KML_NS)
    markers_folder = top_document.find("kml:Folder[kml:name='Markers']", KML_NS)
    assert photos_folder is not None
    assert markers_folder is not None

    moved_photo_folder = photos_folder.find("kml:Folder[kml:name='Ca Photos']", KML_NS)
    moved_marker_folder = markers_folder.find("kml:Folder[kml:name='Ca Markers']", KML_NS)
    assert moved_photo_folder is not None
    assert moved_marker_folder is not None

    ca_document = root.find(
        "kml:Document/kml:Folder[kml:name='IHV']/kml:Document[kml:name='Ca.kml']",
        KML_NS,
    )
    assert ca_document is not None
    assert ca_document.find("kml:Folder[kml:name='Ca Photos']", KML_NS) is None
    assert ca_document.find("kml:Folder[kml:name='Ca Markers']", KML_NS) is None

    moved_style_url = moved_photo_folder.findtext(
        "kml:Placemark/kml:styleUrl",
        default="",
        namespaces=KML_NS,
    )
    assert moved_style_url.startswith("#moved_Ca_kml_photo_style")

    moved_style_id = moved_style_url.lstrip("#")
    moved_style = top_document.find(f"kml:Style[@id='{moved_style_id}']", KML_NS)
    assert moved_style is not None
    assert moved_style.findtext(
        "kml:IconStyle/kml:color",
        default="",
        namespaces=KML_NS,
    ) == BRIGHT_GREEN
    assert moved_style.findtext(
        "kml:LabelStyle/kml:color",
        default="",
        namespaces=KML_NS,
    ) == BRIGHT_GREEN
