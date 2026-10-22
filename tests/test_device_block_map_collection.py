"""Regression tests for final device-block-map payload collection."""

from __future__ import annotations

import csv
from pathlib import Path

from GIS.scripts.generate_device_block_map import collect_mapping


def test_collect_mapping_omits_internal_matching_fields(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Drop internal matching-only fields from the exported mapping payload."""
    csv_path = tmp_path / "GIS" / "IHV Sensors.csv"
    csv_path.parent.mkdir(parents=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "Device Name",
                "Block",
                "Label",
                "Description",
                "Slope",
                "Fix",
                "euid",
                "PostGIS coords",
                "Altitude ASL (m, NAVD88)",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "Device Name": "EM500-CO2-915M-1",
                "Block": "P",
                "Label": "CO2 Sensor - P",
                "Description": "CO2 sensor",
                "Slope": "upslope",
                "Fix": "RTK",
                "euid": "",
                "PostGIS coords": "lat=38.1, lon=-122.2",
                "Altitude ASL (m, NAVD88)": "50.5",
            }
        )
        writer.writerow(
            {
                "Device Name": "RAK12027 Earthquake Sensor",
                "Block": "-",
                "Label": "Earthquake Sensor",
                "Description": "Seismic sensor",
                "Slope": "-",
                "Fix": "",
                "euid": "ac1f09fffe187239",
                "PostGIS coords": "",
                "Altitude ASL (m, NAVD88)": "unknown",
            }
        )

    config_path = tmp_path / "sensors/dashboard/thingsboard-credentials.secret.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("url: https://example.invalid\n", encoding="utf-8")

    monkeypatch.setitem(collect_mapping.__globals__, "REPO_ROOT", tmp_path)
    monkeypatch.setitem(
        collect_mapping.__globals__,
        "_load_live_devices",
        lambda _config_path, _page_size: [
            {
                "device_name": "EM500-CO2-915M-1",
                "dev_eui": "24e124126f015410",
                "application_name": "EM500-CO2-915M",
            }
        ],
    )

    payload = collect_mapping(csv_path=csv_path, config_path=config_path, page_size=100)

    by_device_name = payload["by_device_name"]["EM500-CO2-915M-1"]
    assert set(by_device_name) == {
        "dev_eui",
        "block",
        "label",
        "slope",
        "fix",
        "description",
        "application_name",
        "latitude",
        "longitude",
        "altitude_asl_m",
    }

    by_dev_eui = payload["by_dev_eui"]["24e124126f015410"]
    assert set(by_dev_eui) == {
        "device_name",
        "block",
        "label",
        "slope",
        "fix",
        "description",
        "application_name",
        "latitude",
        "longitude",
        "altitude_asl_m",
    }

    assert set(payload["by_block"]["P"][0]) == {
        "device_name",
        "dev_eui",
        "label",
        "slope",
        "fix",
        "description",
        "latitude",
        "longitude",
        "altitude_asl_m",
    }

    assert set(payload["devices"][0]) == {
        "block",
        "label",
        "slope",
        "fix",
        "description",
        "eui_hint",
        "latitude",
        "longitude",
        "altitude_asl_m",
        "device_name",
        "dev_eui",
        "application_name",
    }

    assert payload["unresolved"] == [
        {
            "device_name": "RAK12027 Earthquake Sensor",
            "block": None,
            "label": "Earthquake Sensor",
            "slope": None,
            "fix": None,
            "description": "Seismic sensor",
            "eui_hint": "ac1f09fffe187239",
            "latitude": None,
            "longitude": None,
            "altitude_asl_m": None,
        }
    ]
