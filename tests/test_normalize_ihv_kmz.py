"""Regression tests for the KMZ normalization helper script."""

from __future__ import annotations

import csv
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "GIS" / "kmz" / "normalize_ihv_kmz.py"))
PLACEMARK_GLOBALS = runpy.run_path(
  str(REPO_ROOT / "GIS" / "kmz" / "kmz_placemark_normalization.py")
)
SE0X_GLOBALS = runpy.run_path(str(REPO_ROOT / "GIS" / "scripts" / "se0x_names.py"))
KMZ_DESCRIPTION_GLOBALS = runpy.run_path(
  str(REPO_ROOT / "GIS" / "kmz" / "kmz_sensor_description.py")
)

normalize_device_placemarks = PLACEMARK_GLOBALS["normalize_device_placemarks"]
normalize_device_placemarks_text = PLACEMARK_GLOBALS["normalize_device_placemarks_text"]
normalize_kmz_name = SE0X_GLOBALS["normalize_kmz_name"]
normalize_container_names = PLACEMARK_GLOBALS["normalize_container_names"]
enrich_normalize_kmz_name = SE0X_GLOBALS["normalize_kmz_name"]
load_sensor_rows = KMZ_DESCRIPTION_GLOBALS["load_sensor_rows"]
se0x_parent_name = SE0X_GLOBALS["se0x_parent_name"]
se0x_sensor_number = SE0X_GLOBALS["se0x_sensor_number"]
sanitize_kml_payload = PLACEMARK_GLOBALS["sanitize_kml_payload"]
resolve_block_field = KMZ_DESCRIPTION_GLOBALS["resolve_block_field"]


def element_text(placemark: ET.Element, tag: str) -> str:
    """Read one normalized KML child element as collapsed text."""
    element = placemark.find(f"{{http://www.opengis.net/kml/2.2}}{tag}")
    return " ".join((element.text or "").split()) if element is not None else ""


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


def test_normalize_device_placemarks_renames_and_restyles_targets() -> None:
    """Rename targeted sensor placemarks and restyle them to the reference marker style."""
    root = ET.fromstring(KML)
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

    summary = normalize_device_placemarks(root, sensor_rows=sensor_rows)

    names = [
        element_text(placemark, "name")
        for placemark in root.findall(".//{http://www.opengis.net/kml/2.2}Placemark")
    ]
    styles = [
        element_text(placemark, "styleUrl")
        for placemark in root.findall(".//{http://www.opengis.net/kml/2.2}Placemark")
    ]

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

    placemarks = root.findall(".//{http://www.opengis.net/kml/2.2}Placemark")
    parent_desc = element_text(placemarks[2], "description")
    sensor_desc = element_text(placemarks[1], "description")
    assert "Device Name: SE0X-LS-2" in parent_desc
    assert "Block: Ca" in parent_desc
    assert "Label: Soil Sensor (Quad) - Ca" in parent_desc
    assert "Slope: upslope" in parent_desc
    assert "Fix Quality: RTK 12/17" in parent_desc
    assert "EUID: a840418ea85dcd91" in parent_desc
    assert "Device Name: SE0X-LS-2 Sensor 2" in sensor_desc
    assert "Label: Soil Sensor (Quad) - Ca Sensor 2" in sensor_desc


def test_normalize_device_placemarks_text_reuses_reference_style() -> None:
    """Normalize device placemarks through the regex/text fallback path."""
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

    updated_payload, summary = normalize_device_placemarks_text(
        KML.encode("utf-8"),
        sensor_rows=sensor_rows,
    )
    updated_text = updated_payload.decode("utf-8")

    assert summary["reference_style"] == "#Layer1-PointStyle1411"
    assert summary["parent_present"] == ["SE0X-LS-2"]
    assert summary["parent_missing"] == ["SE0X-LS-4"]
    assert summary["description_count"] >= 2
    assert "<name>SE0X-LS-2 Sensor 2</name>" in updated_text
    assert updated_text.count("#Layer1-PointStyle1411") >= 6
    assert "#moved_B_North_kml_PhotoIcon116" in updated_text
    assert "#BlockLabelStyle50Opaque" in updated_text


def test_normalize_container_names_strips_kml_suffixes() -> None:
    """Strip trailing .kml from visible Folder and Document names only."""
    root = ET.fromstring(
        """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>IHV.kmz</name>
    <Folder>
      <name>Blocks.kml</name>
      <Document>
        <name>Ca.kml</name>
      </Document>
      <Placemark>
        <name>Point 1.kml</name>
      </Placemark>
    </Folder>
  </Document>
</kml>
"""
    )

    renamed_count = normalize_container_names(root)

    folder = root.find(".//{http://www.opengis.net/kml/2.2}Folder")
    document = root.find(
      ".//{http://www.opengis.net/kml/2.2}Folder/"
      "{http://www.opengis.net/kml/2.2}Document"
    )
    placemark = root.find(".//{http://www.opengis.net/kml/2.2}Placemark")
    assert folder is not None
    assert document is not None
    assert placemark is not None
    assert renamed_count == 2
    assert element_text(folder, "name") == "Blocks"
    assert element_text(document, "name") == "Ca"
    assert element_text(placemark, "name") == "Point 1.kml"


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
    assert resolve_block_field(
        {
            "Block": "",
            "Nearest block suggestion": "Ca (contains coords)",
        }
    ) == ""
    assert resolve_block_field(
        {
            "Block": "Ca",
            "Nearest block suggestion": "P (contains coords)",
        }
    ) == "Ca"


def test_shared_se0x_name_helpers_keep_both_kmz_scripts_aligned() -> None:
    """Keep the KMZ normalizer and enrichment script on one SE0X naming contract."""
    cases = {
        "SE0X-LS-2": ("SE0X-LS-2", "SE0X-LS-2", None),
        "SE0X-LS-2 SOIL 3": ("SE0X-LS-2 Sensor 3", "SE0X-LS-2", 3),
        " SE0X-LS-4   SENSOR   1 ": ("SE0X-LS-4 Sensor 1", "SE0X-LS-4", 1),
        "Ground Rod": ("Ground Rod", None, None),
    }

    for raw_name, (expected_name, expected_parent, expected_sensor) in cases.items():
        assert normalize_kmz_name(raw_name) == expected_name
        assert enrich_normalize_kmz_name(raw_name) == expected_name
        assert se0x_parent_name(raw_name) == expected_parent
        assert se0x_sensor_number(raw_name) == expected_sensor


def test_sanitize_kml_payload_removes_bad_ns_link() -> None:
    """Strip the broken namespace-prefixed link element while preserving valid XML."""
    payload = (
        b"<kml><Folder><atom:link rel=\"app\"></atom:link>"
        b"<ns2:link rel=\"app\"></ns2:link><ns3:link rel=\"app\" />"
        b"</Folder></kml>"
    )

    cleaned = sanitize_kml_payload(payload).decode("utf-8")

    assert "<ns2:link" not in cleaned
    assert "<atom:link" in cleaned
