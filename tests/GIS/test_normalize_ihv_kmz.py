"""Regression tests for the KMZ normalization helper script."""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from functools import partial
from pathlib import Path

import pytest

import GIS.kmz.normalize_ihv_kmz as normalize_command
from GIS.kmz.normalize_ihv_kmz import update_kmz
from GIS.kmz.kmz_sensor_description import load_sensor_rows, resolve_block_field
from GIS.kmz.kml_text_helpers import extract_description_euid, sanitize_kml_payload
from GIS.kmz.kml_tree_queries import (
    child_text,
    find_kml_child_by_name,
    iter_kml_descendants,
    iter_placemarks,
    placemark_style_url,
    require_document,
    visible_name,
)
from GIS.scripts.se0x_names import (
    normalize_kmz_name,
    se0x_parent_name,
    se0x_sensor_number,
)
from common.values.text_values import collapsed_text
from tests.support.kmz_test_support import read_kmz_root, write_kmz_doc


KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <Placemark>
      <name>SE0X-LS-2 SOIL 1</name>
      <styleUrl>#Layer1-PointStyle1411</styleUrl>
      <Point><coordinates>-122.1,38.1,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>SE0X-LS-2 SOIL 2</name>
      <styleUrl>#old-style</styleUrl>
      <description>
SE0X-LS-2 SOIL 2\nupslope\nFix Quality: RTK 12/17\neuid=a840418ea85dcd91
      </description>
      <Point><coordinates>-122.2,38.2,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>SE0X-LS-2</name>
      <styleUrl>#other-style</styleUrl>
      <description>
SE0X-LS-2\nupslope\nFix Quality: RTK 12/17\neuid=a840418ea85dcd91
      </description>
      <Point><coordinates>-122.3,38.3,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>SE0X-LS-4 Sensor 1</name>
      <styleUrl>#sensor4-style</styleUrl>
      <Point><coordinates>-122.4,38.4,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>EM500-CO2-915M-1</name>
      <description>EM500-CO2-915M-1 euid=24e124126f015410</description>
      <styleUrl>#co2-style</styleUrl>
      <Point><coordinates>-122.5,38.5,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>Ground Rod</name>
      <description>Ground Rod\nFix Quality: RTK Fix</description>
      <styleUrl>#ground-style</styleUrl>
      <Point><coordinates>-122.55,38.55,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>Soil Quad B North</name>
      <styleUrl>#moved_B_North_kml_PhotoIcon116</styleUrl>
      <description>
    &lt;img style='width:400px'
    src='files/ihv_20251212_124347964.jpg'/&gt;&lt;br/&gt;&lt;b&gt;&lt;/b&gt;
      </description>
      <Point><coordinates>-122.57,38.57,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>Photo 1 SE0X-LS-2</name>
      <styleUrl>#PhotoIcon123</styleUrl>
      <Point><coordinates>-122.6,38.6,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>Ca</name>
      <styleUrl>#BlockLabelStyle50Opaque</styleUrl>
      <Point><coordinates>-122.61,38.61,0</coordinates></Point>
    </Placemark>
    <Placemark>
      <name>P</name>
      <styleUrl>#poly-style</styleUrl>
      <MultiGeometry></MultiGeometry>
    </Placemark>
  </Document>
</kml>
"""


def test_normalize_cli_passes_custom_paths_and_sensor_sheet(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep the normalization paths, sensor CSV, and report on the shared lifecycle."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "output.kmz"
    sensors_csv = tmp_path / "sensors.csv"
    calls: list[tuple[Path, Path, Path]] = []

    def update(input_file: Path, output_file: Path, *, sensors_csv: Path) -> dict[str, object]:
        """Record command arguments and return a complete normalization summary."""
        calls.append((input_file, output_file, sensors_csv))
        return {
            "reference_style": "#sensor-style",
            "container_name_count": 2,
            "renamed_count": 3,
            "styled_count": 4,
            "description_count": 5,
            "parent_present": ["SE0X-LS-1"],
            "parent_missing": ["SE0X-LS-2"],
        }

    monkeypatch.setattr(
        normalize_command,
        "main",
        partial(normalize_command.main.func, update, **normalize_command.main.keywords),
    )

    assert (
        normalize_command.main(
            (
                "--input",
                str(input_path),
                "--output",
                str(output_path),
                "--sensors-csv",
                str(sensors_csv),
            )
        )
        == 0
    )
    assert calls == [(input_path, output_path, sensors_csv)]
    assert capsys.readouterr().out == (
        "Reference style: #sensor-style\n"
        "Container names updated: 2\n"
        "Renamed placemarks: 3\n"
        "Restyled placemarks: 4\n"
        "Description updates: 5\n"
        "Parent placemarks present: SE0X-LS-1\n"
        "Parent placemarks missing: SE0X-LS-2\n"
    )


def test_extract_description_euid_accepts_exported_colon_separator() -> None:
    """Use immutable EUID metadata from the checked-in migration snapshot."""

    assert extract_description_euid("EUID: a8404185fc5c53fe") == "a8404185fc5c53fe"
    assert extract_description_euid("euid=a8404166ab5c5efb") == "a8404166ab5c5efb"


def test_update_kmz_renames_and_restyles_targets(tmp_path: Path) -> None:
    """Rename targeted sensor placemarks and restyle them to the reference marker style."""
    sensor_rows = {
        "SE0X-LS-2": {
            "Device Name": "SE0X-LS-2",
            "Block": "Ca",
            "Label": "Soil Sensor (Quad) - Ca",
            "Slope": "upslope",
            "Fix": "RTK 12/17",
            "euid": "a840418ea85dcd91",
        },
        "SE0X-LS-2 SENSOR 2": {
            "Device Name": "SE0X-LS-2 Sensor 2",
            "Block": "Ca",
            "Label": "Soil Sensor (Quad) - Ca Sensor 2",
            "Slope": "upslope",
            "Fix": "RTK 12/17",
            "euid": "a840418ea85dcd91",
        },
    }

    source = write_kmz_doc(tmp_path / "input.kmz", KML, {"files/icon.png": b"icon"})
    source_bytes = source.read_bytes()
    sensors_csv = tmp_path / "sensors.csv"
    with sensors_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(next(iter(sensor_rows.values()))))
        writer.writeheader()
        writer.writerows(sensor_rows.values())
    output = tmp_path / "output.kmz"
    summary = update_kmz(source, output, sensors_csv=sensors_csv)
    assert source.read_bytes() == source_bytes
    root = read_kmz_root(output)

    placemarks = list(iter_placemarks(root))
    names = [visible_name(placemark) for placemark in placemarks]
    styles = [placemark_style_url(placemark) for placemark in placemarks]

    assert "SE0X-LS-2 Sensor 2" in names
    assert "SE0X-LS-2" in names
    assert "EM500-CO2-915M-1" in names
    assert "Ground Rod" in names
    assert summary["reference_style"] == "#Layer1-PointStyle1411"
    assert summary["parent_present"] == ["SE0X-LS-2"]
    assert summary["parent_missing"] == ["SE0X-LS-4"]
    assert summary["description_count"] >= 2
    assert summary["styled_count"] == 5
    assert styles[0] == "#Layer1-PointStyle1411"
    assert styles[1] == "#Layer1-PointStyle1411"
    assert styles[2] == "#Layer1-PointStyle1411"
    assert styles[3] == "#Layer1-PointStyle1411"
    assert styles[4] == "#Layer1-PointStyle1411"
    assert styles[5] == "#Layer1-PointStyle1411"
    assert styles[6] == "#moved_B_North_kml_PhotoIcon116"
    assert styles[7] == "#PhotoIcon123"
    assert styles[8] == "#BlockLabelStyle50Opaque"
    assert styles[9] == "#poly-style"

    parent_desc = collapsed_text(child_text(placemarks[2], "description"))
    sensor_desc = collapsed_text(child_text(placemarks[1], "description"))
    assert "Device Name: SE0X-LS-2" in parent_desc
    assert "Block: Ca" in parent_desc
    assert "Label: Soil Sensor (Quad) - Ca" in parent_desc
    assert "Slope: upslope" in parent_desc
    assert "Fix Quality: RTK 12/17" in parent_desc
    assert "EUID: a840418ea85dcd91" in parent_desc
    assert "Device Name: SE0X-LS-2 Sensor 2" in sensor_desc
    assert "Label: Soil Sensor (Quad) - Ca Sensor 2" in sensor_desc


def test_update_kmz_rejects_malformed_doc_kml(tmp_path: Path) -> None:
    """Reject malformed KML instead of normalizing it through a regex fallback."""
    kmz_path = write_kmz_doc(
        tmp_path / "malformed.kmz",
        "not-xml\n"
        "<Placemark>\n"
        "  <name>SE0X-LS-2 Sensor 1</name>\n"
        "  <styleUrl>#Layer1-PointStyle1411</styleUrl>\n"
        "  <Point><coordinates>-122.1,38.1,0</coordinates></Point>\n"
        "</Placemark>\n",
    )
    sensors_csv = tmp_path / "sensors.csv"
    with sensors_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["Device Name", "Block", "Label", "Slope", "Fix", "euid"],
        )
        writer.writeheader()

    with pytest.raises(ET.ParseError):
        update_kmz(kmz_path, tmp_path / "out.kmz", sensors_csv=sensors_csv)


def test_update_kmz_strips_container_kml_suffixes(tmp_path: Path) -> None:
    """Strip trailing .kml from visible Folder and Document names only."""
    # A reference placemark is required by the complete normalization operation.
    kml = KML.replace("<Document>", "<Document><name>IHV.kmz</name>", 1)
    kml = kml.replace(
        "</Document>",
        "<Folder><name>Blocks.kml</name><Document><name>Ca.kml</name>"
        "<Placemark><name>Point 1.kml</name></Placemark></Document></Folder></Document>",
        1,
    )
    source = write_kmz_doc(tmp_path / "input.kmz", kml)
    sensors_csv = tmp_path / "sensors.csv"
    sensors_csv.write_text("Device Name,Block\n", encoding="utf-8")
    output = tmp_path / "output.kmz"
    summary = update_kmz(source, output, sensors_csv=sensors_csv)
    root = read_kmz_root(output)

    document_root = require_document(root)
    folder = find_kml_child_by_name(document_root, "Folder", "Blocks")
    assert folder is not None
    document = find_kml_child_by_name(folder, "Document", "Ca")
    assert document is not None
    placemark = next(iter_kml_descendants(folder, "Placemark"), None)
    assert placemark is not None
    assert summary["container_name_count"] == 2
    assert visible_name(document_root) == "IHV.kmz"
    assert visible_name(folder) == "Blocks"
    assert visible_name(document) == "Ca"
    assert visible_name(placemark) == "Point 1.kml"


def test_load_sensor_rows_normalizes_soil_sensor_names(tmp_path: Path) -> None:
    """Normalize soil-sensor CSV names into the canonical KMZ lookup form."""
    csv_path = tmp_path / "sensors.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["Device Name", "Block", "Label", "Slope", "Fix", "euid"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "Device Name": "SE0X-LS-2 SOIL 3",
                "Block": "Ca",
                "Label": "Soil Sensor (Quad) - Ca Sensor 3",
                "Slope": "upslope",
                "Fix": "RTK 12/17",
                "euid": "a840418ea85dcd91",
            }
        )

    rows = load_sensor_rows(csv_path)

    assert "SE0X-LS-2 SENSOR 3" in rows


def test_resolve_block_field_ignores_removed_suggestion_column() -> None:
    """Use only the maintained Block column for KMZ sensor-row descriptions."""
    assert (
        resolve_block_field(
            {
                "Block": "",
                "Nearest block suggestion": "Ca (contains coords)",
            }
        )
        == ""
    )
    assert (
        resolve_block_field(
            {
                "Block": "Ca",
                "Nearest block suggestion": "P (contains coords)",
            }
        )
        == "Ca"
    )


def test_shared_se0x_name_helpers_normalize_sensor_names() -> None:
    """Keep SE0X naming normalization on the shared owner helper."""
    cases = {
        "SE0X-LS-2": ("SE0X-LS-2", "SE0X-LS-2", None),
        "SE0X-LS-2 SOIL 3": ("SE0X-LS-2 Sensor 3", "SE0X-LS-2", 3),
        " SE0X-LS-4   SENSOR   1 ": ("SE0X-LS-4 Sensor 1", "SE0X-LS-4", 1),
        "Ground Rod": ("Ground Rod", None, None),
    }

    for raw_name, (expected_name, expected_parent, expected_sensor) in cases.items():
        assert normalize_kmz_name(raw_name) == expected_name
        assert se0x_parent_name(raw_name) == expected_parent
        assert se0x_sensor_number(raw_name) == expected_sensor


def test_sanitize_kml_payload_removes_bad_ns_link() -> None:
    """Strip the broken namespace-prefixed link element while preserving valid XML."""
    payload = (
        b'<kml><Folder><atom:link rel="app"></atom:link>'
        b'<ns2:link rel="app"></ns2:link><ns3:link rel="app" />'
        b"</Folder></kml>"
    )

    cleaned = sanitize_kml_payload(payload).decode("utf-8")

    assert "<ns2:link" not in cleaned
    assert "<atom:link" in cleaned
