"""Tests for PostGIS sensor-sheet and dashboard-map comparison."""

from dashboard.compare_sensor_locations import compare_locations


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
