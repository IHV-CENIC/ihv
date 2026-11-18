"""Tests for PostGIS sensor-sheet and dashboard-map comparison."""

from pathlib import Path

from sensors.inventory import compare_sensor_locations
from sensors.inventory import sensor_location_comparison
from sensors.inventory.sensor_location_comparison import compare_locations


def test_compare_locations_resolves_live_aliases_by_dev_eui() -> None:
    """Treat alternate ThingsBoard names as represented by their inventory EUI row."""

    missing, mismatches = compare_locations(
        {
            "SDI-12-LS-US915-6": {
                "dev_eui": "a8404117585fd05d",
                "latitude": None,
                "longitude": None,
            }
        },
        [
            {
                "Device Name": "Apogee SU-221 UV",
                "euid": "a8404117585fd05d",
                "PostGIS coords": "",
            }
        ],
    )

    assert missing == []
    assert mismatches == []


def test_compare_locations_reports_coordinate_drift() -> None:
    """Keep real PostGIS/dashboard coordinate disagreements visible."""

    missing, mismatches = compare_locations(
        {
            "Probe": {
                "dev_eui": "abc",
                "latitude": 38.0,
                "longitude": -122.0,
            }
        },
        [
            {
                "Device Name": "Probe",
                "euid": "abc",
                "PostGIS coords": "lat=38.1, lon=-122.1",
            }
        ],
    )

    assert missing == []
    assert mismatches[0][-1] == "Mismatch"


def test_compare_locations_preserves_missing_and_partial_coordinate_reasons() -> None:
    """Distinguish missing GIS rows from missing coordinates on either represented source."""

    missing, mismatches = compare_locations(
        {
            "Absent": {"latitude": None, "longitude": None},
            "CSV Empty": {"latitude": 38.0, "longitude": -122.0},
            "Map Empty": {"latitude": None, "longitude": None},
        },
        [
            {"Device Name": "CSV Empty", "euid": "", "PostGIS coords": ""},
            {
                "Device Name": "Map Empty",
                "euid": "",
                "PostGIS coords": "lat=38.0, lon=-122.0",
            },
        ],
    )

    assert missing == ["Absent"]
    assert [mismatch[-1] for mismatch in mismatches] == [
        "CSV missing coords",
        "Block map missing coords",
    ]


def test_cli_composes_the_direct_comparison_owner_without_forwarding_it() -> None:
    """Keep reusable comparison policy public only from its direct module."""

    cli_source = Path(compare_sensor_locations.__file__).read_text(encoding="utf-8")

    assert sensor_location_comparison.__all__ == ["compare_locations"]
    assert not hasattr(compare_sensor_locations, "compare_locations")
    assert "_sensor_location_comparison.compare_locations(" in cli_source
