"""Tests for live-catalog boundary and sensor source-record adapters."""

from __future__ import annotations

import csv
from pathlib import Path

from map.ingestion.boundaries import boundary_records_from_source
from map.ingestion.sensors import sensor_records_from_csv


ALTITUDE_ASL_HEADER = "Altitude ASL (m, NAVD88)"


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


def test_boundary_records_type_ugcs_envelopes_separately_from_blocks(
    tmp_path: Path,
) -> None:
    """UgCS mission envelopes remain geometry but never enter the vineyard-block namespace."""

    source = tmp_path / "boundaries"
    source.mkdir()
    (source / "Ca.kml").write_text(
        """
        <kml><Document><Placemark><name>Ca</name><Polygon><outerBoundaryIs><LinearRing>
            <coordinates>-122,38 -121,38 -121,39</coordinates>
        </LinearRing></outerBoundaryIs></Polygon></Placemark></Document></kml>
        """,
        encoding="utf-8",
    )
    (source / "Big 1.kml").write_text(
        """
        <kml><Document><Placemark><name>Big 1/Still boundary</name><Polygon>
          <outerBoundaryIs><LinearRing>
            <coordinates>-123,37 -120,37 -120,40</coordinates>
          </LinearRing></outerBoundaryIs>
        </Polygon></Placemark></Document></kml>
        """,
        encoding="utf-8",
    )

    records = {
        str(record["boundary_name"]): record for record in boundary_records_from_source(source)
    }

    assert records["Ca"]["boundary_type"] == "vineyard_block"
    assert records["Ca"]["boundary_id"] == "vineyard_block:ca"
    assert records["Big 1/Still boundary"]["boundary_type"] == "ugcs_route_boundary"
    assert records["Big 1/Still boundary"]["boundary_id"] == (
        "ugcs_route_boundary:big-1-still-boundary"
    )


def test_sensor_records_from_csv_use_postgis_coordinates(tmp_path: Path) -> None:
    """Sensor adaptation uses PostGIS coordinates, altitude, and Influx identities."""

    csv_path = tmp_path / "sensors.csv"
    influx_path = tmp_path / "influx-devices.csv"
    csv_path.write_text(
        "\n".join(
            [
                (
                    "Device Name,Block,Label,Description,Slope,Fix,IDB Device Name,euid,"
                    'Thingsboard coords,PostGIS coords,"Altitude ASL (m, NAVD88)"'
                ),
                (
                    "SE01-LS,Ca,Soil,Probe,Upper,RTK,SE01-LS,a84041,"
                    '"lat=38.1, lon=-122.1","lat=38.2, lon=-122.2",24.5'
                ),
                (
                    "Soil Matric Sensor,B North,Soil,Probe,Lower,RTK,"
                    "SDI-12-LS-US915-4 ( TEROS 22 ),a84042,"
                    '"lat=38.3, lon=-122.3","lat=38.4, lon=-122.4",25.5'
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
    assert record["coordinate_source"] == "postgis"
    assert record["geometry"] == {"type": "Point", "coordinates": [-122.2, 38.2]}
    assert record["altitude_asl_m"] == 24.5
    assert record["altitude_vertical_datum"] == "NAVD88"
    assert record["idb_device_name"] == "SE01-LS"
    assert record["influx_bucket"] == "ihv"
    assert record["influx_device_id"] == "SE01-LS"
    assert record["influx_tags"] == {"device_name": "SE01-LS"}
    assert record["influx_tag_source"] == str(influx_path)
    assert record["source_references"] == [str(csv_path), str(influx_path)]

    parenthetical = records[1]
    assert parenthetical["idb_device_name"] == "SDI-12-LS-US915-4 ( TEROS 22 )"
    assert parenthetical["influx_device_id"] == "SDI-12-LS-US915-4"


def test_sensor_records_ignore_other_location_devices_by_name_or_eui(
    tmp_path: Path,
) -> None:
    """Prevent excluded devices from reaching PostGIS even with valid coordinates."""

    csv_path = tmp_path / "sensors.csv"
    csv_path.write_text(
        "\n".join(
            [
                "Device Name,euid,PostGIS coords",
                'RS485-LS-US915,a84041e1ad5c46f8,"lat=38.1, lon=-122.1"',
                'Renamed thermostat,24e124715d483200,"lat=38.2, lon=-122.2"',
                'SE01-LS-1,a8404166ab5c5efb,"lat=38.3, lon=-122.3"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    records = sensor_records_from_csv(csv_path, influx_source=None)

    assert [record["sensor_name"] for record in records] == ["SE01-LS-1"]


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

    assert len(all_records) == 41
    assert all("influx_device_id" in record for record in all_records)
    assert set(records) == set(expected)
    for device_name, (dev_eui, block_id) in expected.items():
        assert records[device_name]["dev_eui"] == dev_eui
        assert records[device_name]["block_id"] == block_id
        assert records[device_name]["influx_device_id"] == device_name


def test_checked_in_sensor_export_uses_navd88_asl_and_unknown_placeholders() -> None:
    """Keep measured and explicitly derived ASL values in the operational export."""

    with Path("GIS/IHV Sensors.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    assert ALTITUDE_ASL_HEADER in (reader.fieldnames or [])
    assert "GPS altitude (m)" not in (reader.fieldnames or [])
    measured = [row for row in rows if row[ALTITUDE_ASL_HEADER] != "unknown"]
    unknown = [row for row in rows if row[ALTITUDE_ASL_HEADER] == "unknown"]
    assert len(measured) == 41
    assert len(unknown) == 2
    assert all(float(row[ALTITUDE_ASL_HEADER]) > 0.0 for row in measured)
    by_name = {row["Device Name"]: row for row in rows}
    assert "RS485-LS-US915" not in by_name
    assert "WT201-915M" not in by_name
    office_altitude = by_name["SenseCAP-S2103-CO2-2"][ALTITUDE_ASL_HEADER]
    assert office_altitude == "60.537"
    assert by_name["EM500-PP-4842"][ALTITUDE_ASL_HEADER] == office_altitude
    assert by_name["SenseCAP-S2103-CO2-1"][ALTITUDE_ASL_HEADER] == office_altitude
    apogee = by_name["Apogee SU-221 UV"]
    atmos = by_name["SDI-12-LS-US915-3"]
    assert apogee["PostGIS coords"] == atmos["PostGIS coords"]
    assert apogee[ALTITUDE_ASL_HEADER] == atmos[ALTITUDE_ASL_HEADER] == "62.264"
    assert apogee["IDB Device Name"] == "SDI-12-LS-US915-6"

    spatial_by_name = {
        record["sensor_name"]: record for record in sensor_records_from_csv()
    }
    for device_name in ("EM500-PP-4842", "SenseCAP-S2103-CO2-1"):
        assert spatial_by_name[device_name]["altitude_asl_m"] == 60.537
        assert spatial_by_name[device_name]["altitude_status"] == (
            "derived_shared_office_reference"
        )
        assert spatial_by_name[device_name]["altitude_reference_sensor_id"] == (
            "sensor:sensecap-s2103-co2-2"
        )
    assert spatial_by_name["Apogee SU-221 UV"]["altitude_status"] == (
        "derived_co_mounted"
    )
