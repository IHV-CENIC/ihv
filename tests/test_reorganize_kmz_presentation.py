"""Regression tests for the KMZ presentation reorganization helper script."""

from __future__ import annotations

from pathlib import Path

from GIS.kmz.reorganize_kmz_presentation import (
    BRIGHT_GREEN,
    DEFAULT_INPUT,
    update_kmz,
)
from GIS.kmz.kml_style_helpers import resolve_style_selector
from GIS.kmz.kml_tree_queries import (
    KML_NS,
    child_text,
    find_kml_child_by_name,
    placemark_style_url,
    require_document,
)
from tests.kmz_test_support import REPO_ROOT, read_kmz_root, write_kmz_doc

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


def test_default_input_tracks_archived_migration_snapshot() -> None:
    """Keep the presentation helper pointed at the archived checked-in snapshot."""
    assert DEFAULT_INPUT == REPO_ROOT / "GIS" / "IHV-2026-06-24.kmz"


def test_update_kmz_moves_block_folders_and_recolors_styles(tmp_path: Path) -> None:
    """Promote block photo/marker folders and recolor cloned styles when requested."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"

    write_kmz_doc(input_path, SAMPLE_KML)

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

    root = read_kmz_root(output_path)

    top_document = require_document(root)

    photos_folder = find_kml_child_by_name(top_document, "Folder", "Photos")
    markers_folder = find_kml_child_by_name(top_document, "Folder", "Markers")
    assert photos_folder is not None
    assert markers_folder is not None

    moved_photo_folder = find_kml_child_by_name(photos_folder, "Folder", "Ca Photos")
    moved_marker_folder = find_kml_child_by_name(markers_folder, "Folder", "Ca Markers")
    assert moved_photo_folder is not None
    assert moved_marker_folder is not None

    ihv_folder = find_kml_child_by_name(top_document, "Folder", "IHV")
    assert ihv_folder is not None
    ca_document = find_kml_child_by_name(ihv_folder, "Document", "Ca.kml")
    assert ca_document is not None
    assert find_kml_child_by_name(ca_document, "Folder", "Ca Photos") is None
    assert find_kml_child_by_name(ca_document, "Folder", "Ca Markers") is None

    moved_photo_placemark = find_kml_child_by_name(moved_photo_folder, "Placemark", "Photo 1")
    assert moved_photo_placemark is not None
    moved_style_url = placemark_style_url(moved_photo_placemark)
    assert moved_style_url.startswith("#moved_Ca_kml_photo_style")

    moved_style = resolve_style_selector(top_document, moved_style_url)
    assert moved_style is not None
    icon_style = moved_style.find("kml:IconStyle", KML_NS)
    label_style = moved_style.find("kml:LabelStyle", KML_NS)
    assert icon_style is not None
    assert label_style is not None
    assert child_text(icon_style, "color") == BRIGHT_GREEN
    assert child_text(label_style, "color") == BRIGHT_GREEN
