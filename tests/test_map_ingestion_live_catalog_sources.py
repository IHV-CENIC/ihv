"""Tests for live-catalog boundary and sensor source-record adapters."""

from __future__ import annotations

from pathlib import Path

from map.ingestion.boundaries import boundary_records_from_source
from map.ingestion.sensors import sensor_records_from_csv


def _write_influx_device_csv(path: Path, device_names: list[str]) -> None:
    """Write the Flux annotated CSV shape used by the checked-in Influx export."""

    lines = [
        "#group,false,false,true,false",
        "#datatype,string,long,string,string",
        "#default,_result,,,",
        ",result,table,device_name,_value",
    ]
    lines.extend(
        f",,{index},{device_name},{device_name}"
        for index, device_name in enumerate(device_names)
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_boundary_records_from_kml_source_close_rings(tmp_path: Path) -> None:
    """KML boundary adaptation closes rings and preserves stable spatial metadata."""

    kml = tmp_path / "blocks.kml"
    kml.write_text(
        """
        <kml><Document><Placemark><name>Block A</name><Polygon><outerBoundaryIs>
        <LinearRing><coordinates>-122,38,0 -121,38,0 -121,39,0</coordinates></LinearRing>
        </outerBoundaryIs></Polygon></Placemark></Document></kml>
        """,
        encoding="utf-8",
    )

    records = boundary_records_from_source(kml)

    assert len(records) == 1
    record = records[0]
    assert record["boundary_id"] == "vineyard_block:block-a"
    assert record["bbox"] == [-122.0, 38.0, -121.0, 39.0]
    ring = record["geometry"]["coordinates"][0][0]
    assert ring[0] == ring[-1]


def test_sensor_records_from_csv_prefer_thingsboard_coordinates(tmp_path: Path) -> None:
    """Sensor adaptation prefers ThingsBoard coordinates and joins Influx identities."""

    csv_path = tmp_path / "sensors.csv"
    influx_path = tmp_path / "influx-devices.csv"
    csv_path.write_text(
        "\n".join(
            [
                (
                    "Device Name,Block,Label,Description,Slope,Fix,IDB Device Name,euid,"
                    "Thingsboard coords,kmz coords"
                ),
                (
                    "SE01-LS,Ca,Soil,Probe,Upper,RTK,SE01-LS,a84041,"
                    '"lat=38.1, lon=-122.1","lat=38.2, lon=-122.2"'
                ),
                (
                    "Soil Matric Sensor,B North,Soil,Probe,Lower,RTK,"
                    "SDI-12-LS-US915-4 ( TEROS 22 ),a84042,"
                    '"lat=38.3, lon=-122.3","lat=38.4, lon=-122.4"'
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _write_influx_device_csv(influx_path, ["SE01-LS", "SDI-12-LS-US915-4"])

    records = sensor_records_from_csv(csv_path, influx_source=influx_path)

    assert len(records) == 2
    record = records[0]
    assert record["sensor_id"] == "sensor:se01-ls"
    assert record["block_id"] == "Ca"
    assert record["coordinate_source"] == "thingsboard"
    assert record["geometry"] == {"type": "Point", "coordinates": [-122.1, 38.1]}
    assert record["idb_device_name"] == "SE01-LS"
    assert record["influx_bucket"] == "ihv"
    assert record["influx_device_id"] == "SE01-LS"
    assert record["influx_tags"] == {"device_name": "SE01-LS"}
    assert record["influx_tag_source"] == str(influx_path)
    assert record["source_references"] == [str(csv_path), str(influx_path)]

    parenthetical = records[1]
    assert parenthetical["idb_device_name"] == "SDI-12-LS-US915-4 ( TEROS 22 )"
    assert parenthetical["influx_device_id"] == "SDI-12-LS-US915-4"


def test_checked_in_sensor_export_links_the_four_verified_em500_devices() -> None:
    """Keep verified EM500 GIS rows joined to their live Influx device names."""

    expected = {
        "EM500-CO2-915M-5": ("24e124126f426180", "B North"),
        "EM500-CO2-915M-6": ("24e124126f427032", "Ca"),
        "EM500-CO2-915M-7": ("24e124126f427423", "F"),
        "EM500-CO2-915M-8": ("24e124126f427446", "P"),
    }
    all_records = sensor_records_from_csv()
    records = {
        record["sensor_name"]: record
        for record in all_records
        if record["sensor_name"] in expected
    }

    assert len(all_records) == 40
    assert all("influx_device_id" in record for record in all_records)
    assert set(records) == set(expected)
    for device_name, (dev_eui, block_id) in expected.items():
        assert records[device_name]["dev_eui"] == dev_eui
        assert records[device_name]["block_id"] == block_id
        assert records[device_name]["influx_device_id"] == device_name
