"""Regression tests for direct sensor-sheet row enrichment policy."""

from __future__ import annotations

from inspect import signature
from pathlib import Path

from GIS.scripts.coordinate_parsing import (
    format_coordinate_pair,
    parse_first_kml_coordinate_point,
    parse_kml_coordinate_points,
)
from GIS.scripts import (
    enrich_sensor_sheet,
    enrich_sensor_sheet_blocks,
    enrich_sensor_sheet_reference,
)
from GIS.scripts.enrich_sensor_sheet_rows import (
    enrich_row,
    ensure_fieldnames,
    extract_thingsboard_coordinates,
)
from GIS.scripts.enrich_sensor_sheet_blocks import infer_block_from_coords
from GIS.scripts.enrich_sensor_sheet_reference import SensorSheetEnrichmentReference
from ingestion.spatial.spatial_kml import parse_kml_polygons


CURRENT_SENSOR_CSV_HEADERS = [
    "Device Name",
    "Block",
    "Label",
    "Description",
    "Slope",
    "Fix",
    "IDB Device Name",
    "euid",
    "Thingsboard coords",
    "PostGIS coords",
    "Altitude ASL (m, NAVD88)",
    "Firmware version",
    "Nearest block (thingsboard)",
    "Nearest block (postgis)",
]

SAMPLE_BLOCK_POLYGONS = {
    "B North": [
        [
            (-122.8950, 38.4638),
            (-122.8938, 38.4638),
            (-122.8938, 38.4617),
            (-122.8950, 38.4617),
            (-122.8950, 38.4638),
        ]
    ],
    "Ca": [
        [
            (-122.8910, 38.4608),
            (-122.8900, 38.4608),
            (-122.8900, 38.4598),
            (-122.8910, 38.4598),
            (-122.8910, 38.4608),
        ]
    ],
}

SAMPLE_BLOCK_BOUNDS = {
    "B North": [(-122.8950, 38.4617, -122.8938, 38.4638)],
    "Ca": [(-122.8910, 38.4598, -122.8900, 38.4608)],
}


def test_command_does_not_export_row_policy_facades() -> None:
    """Keep pure row transforms on their direct owner instead of the package command."""
    row_policy_names = {
        "ENRICHMENT_HEADERS",
        "enrich_row",
        "ensure_fieldnames",
        "extract_thingsboard_coordinates",
        "parse_float",
    }

    assert not row_policy_names.intersection(enrich_sensor_sheet.__dict__)


def test_dead_nearest_block_suggestion_stays_absent() -> None:
    """Keep the unreferenced all-coordinate suggestion helper retired."""

    assert "nearest_block_suggestion" not in enrich_sensor_sheet_blocks.__dict__


def test_row_enrichment_requires_the_direct_typed_reference() -> None:
    """Keep source matching on its direct owner without parallel-map compatibility args."""

    assert enrich_sensor_sheet_reference.__all__ == [
        "SensorSheetEnrichmentReference",
        "SensorSheetRowEvidence",
    ]
    assert tuple(signature(enrich_row).parameters) == ("row", "reference")


def test_enrichment_reference_resolves_inventory_base_name_and_exact_postgis_name() -> None:
    """Resolve source evidence before the row-projection owner applies output fields."""

    reference = SensorSheetEnrichmentReference(
        thingsboard_by_name={
            "Probe-1": {
                "device_name": "Probe-1",
                "thingsboard_coords": "lat=38.1, lon=-122.1",
            }
        },
        thingsboard_by_dev_eui={},
        postgis_by_name={
            "Sheet Probe": {
                "device_name": "Sheet Probe",
                "postgis_coords": "lat=38.2, lon=-122.2",
            }
        },
        postgis_by_dev_eui={},
        block_polygons={},
        block_bounds={},
    )

    evidence = reference.evidence_for(
        {
            "Device Name": " Sheet Probe ",
            "IDB Device Name": "Probe-1 ( TEROS 22 )",
            "euid": "",
        }
    )

    assert evidence.inventory_name == "Probe-1 ( TEROS 22 )"
    assert evidence.thingsboard is reference.thingsboard_by_name["Probe-1"]
    assert evidence.postgis is reference.postgis_by_name["Sheet Probe"]


def test_sensor_enrichment_has_no_kmz_reference_or_compatibility_modules() -> None:
    """Keep live PostGIS as the only GIS source for maintained sensor-sheet enrichment."""

    retired = (
        Path("GIS/scripts/enrich_sensor_sheet_kmz.py"),
        Path("GIS/scripts/enrich_sensor_sheet_kmz_points.py"),
        Path("dashboard/update_csv_locations.py"),
    )
    active = (
        Path("GIS/scripts/enrich_sensor_sheet.py"),
        Path("GIS/scripts/enrich_sensor_sheet_rows.py"),
        Path("GIS/scripts/enrich_sensor_sheet_postgis.py"),
    )

    assert all(not path.exists() for path in retired)
    assert all("kmz" not in path.read_text(encoding="utf-8").lower() for path in active)


def test_ensure_fieldnames_preserves_current_sensor_csv_header_contract() -> None:
    """Keep the maintained GIS sensor CSV header list stable under enrichment rewrites."""
    assert ensure_fieldnames(list(CURRENT_SENSOR_CSV_HEADERS)) == CURRENT_SENSOR_CSV_HEADERS


def test_ensure_fieldnames_preserves_unmanaged_extra_headers() -> None:
    """Preserve extra input headers once they are no longer a named compatibility case."""
    fieldnames = [*CURRENT_SENSOR_CSV_HEADERS, "Nearest block suggestion"]

    assert ensure_fieldnames(fieldnames) == fieldnames


def test_shared_coordinate_formatter_keeps_postgis_sheet_values_stable() -> None:
    """Keep canonical coordinate formatting aligned with PostGIS sheet values."""
    assert (
        format_coordinate_pair(
            lat=38.462125325,
            lon=-122.898494148,
        )
        == "lat=38.462125325, lon=-122.898494148"
    )


def test_shared_kml_coordinate_parser_reads_lon_lat_points() -> None:
    """Parse KML lon/lat coordinate text while ignoring invalid tokens."""
    points = parse_kml_coordinate_points("-122.890492766,38.460195178,0 bad -122.1,38.1")

    assert points == [(-122.890492766, 38.460195178), (-122.1, 38.1)]
    assert parse_first_kml_coordinate_point("\n -122.5,38.5,12 -122.6,38.6,0") == (
        -122.5,
        38.5,
    )
    assert parse_first_kml_coordinate_point("bad") is None


def test_sorter_kml_loader_uses_shared_coordinate_parser(tmp_path) -> None:
    """Parse sorter block polygons with the shared KML coordinate parser."""
    (tmp_path / "B_North.kml").write_text(
        """
        <kml>
          <Document>
            <Placemark>
              <Polygon>
                <outerBoundaryIs>
                  <LinearRing>
                    <coordinates>
                      -122.8950,38.4638,0 invalid
                      -122.8938,38.4638,0 -122.8938,38.4617,0
                    </coordinates>
                  </LinearRing>
                </outerBoundaryIs>
              </Polygon>
            </Placemark>
          </Document>
        </kml>
        """,
        encoding="utf-8",
    )

    assert parse_kml_polygons(tmp_path) == {
        "B_North": [
            [
                (-122.8950, 38.4638),
                (-122.8938, 38.4638),
                (-122.8938, 38.4617),
            ]
        ]
    }


def test_extract_thingsboard_coordinates_requires_canonical_keys() -> None:
    """Require canonical latitude/longitude keys when extracting ThingsBoard coordinates."""
    assert (
        extract_thingsboard_coordinates(
            {"latitude": 38.462125325, "longitude": -122.898494148}
        )
        == "lat=38.462125325, lon=-122.898494148"
    )
    assert extract_thingsboard_coordinates({"lat": 38.462125325, "lon": -122.898494148}) == ""


def test_enrich_row_uses_exact_postgis_sensor_for_parent_row() -> None:
    """Use the exact PostGIS parent record instead of another row sharing its EUI."""
    enriched = enrich_row(
        {
            "Device Name": "SE0X-LS-2",
            "Block": "Ca",
            "Description": "",
            "Match with EUI": "",
            "IDB Device Name": "SE0X-LS-2",
            "euid": "a840418ea85dcd91",
            "Thingsboard coords": "",
            "PostGIS coords": "",
        },
        reference=SensorSheetEnrichmentReference(
            thingsboard_by_name={},
            thingsboard_by_dev_eui={},
            postgis_by_name={
                "SE0X-LS-2": {
                    "postgis_coords": "lat=38.460175551, lon=-122.890505328",
                    "altitude_asl_m": 56.517,
                    "block": "Ca",
                },
                "SE0X-LS-2 Sensor 2": {
                    "postgis_coords": "lat=38.460185605, lon=-122.890499908",
                    "altitude_asl_m": 56.4963,
                    "block": "Ca",
                },
            },
            postgis_by_dev_eui={},
            block_polygons=SAMPLE_BLOCK_POLYGONS,
            block_bounds=SAMPLE_BLOCK_BOUNDS,
        ),
    )

    assert enriched["PostGIS coords"] == "lat=38.460175551, lon=-122.890505328"
    assert enriched["Altitude ASL (m, NAVD88)"] == "56.517"


def test_enrich_row_marks_unlocated_inventory_altitude_unknown() -> None:
    """Keep the requested altitude column populated when a device has no field fix."""

    enriched = enrich_row(
        {"Device Name": "Unlocated", "IDB Device Name": "Unlocated", "euid": ""},
        reference=SensorSheetEnrichmentReference(
            thingsboard_by_name={},
            thingsboard_by_dev_eui={},
            postgis_by_name={},
            postgis_by_dev_eui={},
            block_polygons=SAMPLE_BLOCK_POLYGONS,
            block_bounds=SAMPLE_BLOCK_BOUNDS,
        ),
    )

    assert enriched["Altitude ASL (m, NAVD88)"] == "unknown"
    assert enriched["Firmware version"] == "unknown"


def test_infer_block_from_coords_uses_direct_inventory_rows_only() -> None:
    """Infer a block only from direct inventory row coordinates, not unrelated records."""
    inferred = infer_block_from_coords(
        {
            "Device Name": "EM500-CO2-915M-5",
            "Block": "",
            "IDB Device Name": "EM500-CO2-915M-5",
            "Thingsboard coords": "lat=38.0, lon=-122.0",
            "PostGIS coords": "lat=38.463355, lon=-122.894541",
        },
        block_polygons=SAMPLE_BLOCK_POLYGONS,
        block_bounds=SAMPLE_BLOCK_BOUNDS,
    )

    assert inferred == "B North"


def test_enrich_row_populates_requested_columns() -> None:
    """Populate ThingsBoard, PostGIS, altitude, firmware, and block columns."""
    enriched = enrich_row(
        {
            "Device Name": "SE01-LS-dd933",
            "Block": "F ",
            "Description": "LoRaWAN soil/environment sensor node",
            "Match with EUI": "dd933",
            "IDB Device Name": "SE01-LS-4",
            "euid": "a840412f365dd933",
            "Thingsboard coords": "",
            "PostGIS coords": "",
            "Altitude ASL (m, NAVD88)": "",
            "Firmware version": "",
            "Nearest block (thingsboard)": "",
            "Nearest block (postgis)": "",
        },
        reference=SensorSheetEnrichmentReference(
            thingsboard_by_name={},
            thingsboard_by_dev_eui={
                "a840412f365dd933": {
                    "device_name": "SE01-LS-4",
                    "dev_eui": "a840412f365dd933",
                    "thingsboard_coords": "lat=38.462, lon=-122.894",
                    "firmware_version": "1.3.2",
                }
            },
            postgis_by_name={},
            postgis_by_dev_eui={
                "a840412f365dd933": {
                    "postgis_coords": "lat=38.462, lon=-122.894",
                    "altitude_asl_m": 34.688,
                    "block": "B North",
                }
            },
            block_polygons=SAMPLE_BLOCK_POLYGONS,
            block_bounds=SAMPLE_BLOCK_BOUNDS,
        ),
    )

    assert enriched["IDB Device Name"] == "SE01-LS-4"
    assert enriched["euid"] == "a840412f365dd933"
    assert enriched["Thingsboard coords"] == "lat=38.462, lon=-122.894"
    assert enriched["PostGIS coords"] == "lat=38.462, lon=-122.894"
    assert enriched["Altitude ASL (m, NAVD88)"] == "34.688"
    assert enriched["Firmware version"] == "1.3.2"
    assert enriched["Block"] == "B North"
    assert enriched["Nearest block (thingsboard)"] == "B North (contains coords)"
    assert enriched["Nearest block (postgis)"] == "B North (contains coords)"
