"""Regression tests for canonical PostGIS sensor-sheet reference loading."""

from __future__ import annotations

from GIS.scripts.enrich_sensor_sheet_postgis import (
    build_postgis_reference,
    merge_rows_with_postgis,
)
from GIS.scripts.enrich_sensor_sheet_reference import SensorSheetEnrichmentReference
from ingestion.catalog.postgis_reference import block_polygons_from_rows


def sample_reference():
    """Return one parent/child sensor reference inside a canonical block."""

    return build_postgis_reference(
        [
            (
                "SE0X-LS-2",
                "A840418EA85DCD91",
                "Ca",
                56.517,
                -122.890505328,
                38.460175551,
                {"label": "Soil Sensor - Ca", "fix": "RtkFix"},
            ),
            (
                "SE0X-LS-2 Sensor 1",
                "A840418EA85DCD91",
                "Ca",
                56.4811,
                -122.890492766,
                38.460195178,
                {"label": "Soil Sensor - Ca Sensor 1", "fix": "RtkFix"},
            ),
        ],
        [
            (
                "Ca",
                {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [
                            [
                                [-122.891, 38.4598],
                                [-122.89, 38.4598],
                                [-122.89, 38.4608],
                                [-122.891, 38.4598],
                            ]
                        ]
                    ],
                },
            )
        ],
    )


def test_build_postgis_reference_keeps_altitude_and_parent_eui_preference() -> None:
    """Normalize PostGIS coordinates and prefer parent rows for shared-EUI fallback."""

    reference = sample_reference()

    assert reference.sensors_by_name["SE0X-LS-2 Sensor 1"]["altitude_asl_m"] == 56.4811
    assert reference.sensors_by_dev_eui["a840418ea85dcd91"]["device_name"] == "SE0X-LS-2"
    assert reference.sensors_by_name["SE0X-LS-2"]["postgis_coords"] == (
        "lat=38.460175551, lon=-122.890505328"
    )
    assert set(reference.block_polygons) == {"Ca"}


def test_enrichment_reference_combines_thingsboard_and_postgis_indexes() -> None:
    """Bundle live source indexes once before row-level evidence resolution."""

    postgis = sample_reference()
    thingsboard_by_name = {"SE0X-LS-2": {"device_name": "SE0X-LS-2"}}
    thingsboard_by_dev_eui = {"a840418ea85dcd91": thingsboard_by_name["SE0X-LS-2"]}

    reference = SensorSheetEnrichmentReference.from_postgis(
        thingsboard_by_name=thingsboard_by_name,
        thingsboard_by_dev_eui=thingsboard_by_dev_eui,
        postgis=postgis,
    )

    assert reference.thingsboard_by_name is thingsboard_by_name
    assert reference.postgis_by_name is postgis.sensors_by_name
    assert reference.block_polygons is postgis.block_polygons


def test_build_postgis_reference_omits_other_location_devices() -> None:
    """Do not let stale excluded rows in PostGIS re-enter the maintained GIS sheet."""

    reference = build_postgis_reference(
        [
            (
                "RS485-LS-US915",
                "a84041e1ad5c46f8",
                None,
                None,
                -122.1,
                38.1,
                {},
            ),
            ("SE01-LS-1", "a8404166ab5c5efb", "Cc", 50.0, -122.2, 38.2, {}),
        ],
        [
            (
                "Cc",
                {
                    "type": "Polygon",
                    "coordinates": [
                        [[-122.3, 38.1], [-122.1, 38.1], [-122.1, 38.3], [-122.3, 38.1]]
                    ],
                },
            )
        ],
    )

    assert [sensor["device_name"] for sensor in reference.sensors] == ["SE01-LS-1"]


def test_merge_rows_with_postgis_restores_missing_spatial_rows() -> None:
    """Append a missing PostGIS child without duplicating an existing parent row."""

    fieldnames = [
        "Device Name",
        "Block",
        "Label",
        "Description",
        "Slope",
        "Fix",
        "IDB Device Name",
        "euid",
        "PostGIS coords",
    ]
    merged = merge_rows_with_postgis(
        [{"Device Name": "SE0X-LS-2", "Block": "Ca"}],
        fieldnames=fieldnames,
        reference=sample_reference(),
    )

    assert [row["Device Name"] for row in merged] == [
        "SE0X-LS-2",
        "SE0X-LS-2 Sensor 1",
    ]
    assert merged[1]["euid"] == "a840418ea85dcd91"
    assert merged[1]["Label"] == "Soil Sensor - Ca Sensor 1"


def test_merge_rows_with_postgis_replaces_a_stale_unique_eui_name() -> None:
    """Treat a unique DevEUI as a rename instead of appending a duplicate sensor row."""

    reference = build_postgis_reference(
        [
            (
                "Apogee SU-221 UV",
                "a8404117585fd05d",
                "I",
                62.264,
                -122.899242712,
                38.455323544,
                {
                    "label": "UV Sensor",
                    "description": "Apogee SU-221 UV Sensor",
                    "fix": "RTK",
                    "idb_device_name": "SDI-12-LS-US915-6",
                },
            )
        ],
        [
            (
                "I",
                {
                    "type": "Polygon",
                    "coordinates": [
                        [[-123.0, 38.4], [-122.8, 38.4], [-122.8, 38.6], [-123.0, 38.4]]
                    ],
                },
            )
        ],
    )
    merged = merge_rows_with_postgis(
        [
            {
                "Device Name": "Apogee SU-221 UV Sensor",
                "Label": "Old label",
                "Description": "Old description",
                "Fix": "Old fix",
                "IDB Device Name": "SDI-12-LS-US915-6",
                "euid": "a8404117585fd05d",
            },
            {
                "Device Name": "Apogee SU-221 UV",
                "Label": "UV Sensor",
                "Description": "Apogee SU-221 UV Sensor",
                "Fix": "RTK",
                "IDB Device Name": "SDI-12-LS-US915-6",
                "euid": "a8404117585fd05d",
            },
        ],
        fieldnames=[
            "Device Name",
            "Label",
            "Description",
            "Slope",
            "Fix",
            "IDB Device Name",
            "euid",
        ],
        reference=reference,
    )

    assert merged == [
        {
            "Device Name": "Apogee SU-221 UV",
            "Label": "UV Sensor",
            "Description": "Apogee SU-221 UV Sensor",
            "Fix": "RTK",
            "IDB Device Name": "SDI-12-LS-US915-6",
            "euid": "a8404117585fd05d",
            "Slope": "",
        }
    ]


def test_postgis_boundary_rows_are_the_shared_polygon_reference() -> None:
    """Normalize live boundary GeoJSON without a KML fallback."""

    polygons = block_polygons_from_rows(
        [
            (
                "Ca",
                '{"type":"Polygon","coordinates":[[[-122.9,38.4],'
                "[-122.8,38.4],[-122.8,38.5],[-122.9,38.4]]]}",
            )
        ]
    )

    assert polygons == {
        "Ca": [[(-122.9, 38.4), (-122.8, 38.4), (-122.8, 38.5), (-122.9, 38.4)]]
    }
