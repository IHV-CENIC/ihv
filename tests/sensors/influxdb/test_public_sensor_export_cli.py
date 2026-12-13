"""Exercise the standalone public sensor exporter with a controlled API."""

import csv
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.influxdb.public_readings import PublicReadingsContract
from tests.support.http_response_support import FakeHTTPResponse
from tests.support.sensor_export_test_support import exporter as exporter

API_COLUMNS = PublicReadingsContract(True, True, True).columns
COLUMNS = (
    *API_COLUMNS,
    "probe_channel",
    "probe_latitude",
    "probe_longitude",
    "probe_altitude_asl_m",
)
MEASUREMENTS = ["soil_water_2", "matric_potential_kpa", "temperature"]


@pytest.fixture
def readings_api(monkeypatch, exporter):
    """Return the live catalog shape and a sparse, paginated public response."""
    requests = []

    def request(req, timeout):
        assert not req.has_header("Authorization")
        url = urlsplit(req.full_url)
        if url.path.endswith("/measurements"):
            return FakeHTTPResponse.from_json({"measurements": MEASUREMENTS})
        params = {key: values[0] for key, values in parse_qs(url.query).items()}
        requests.append(params)
        assert (
            params["include_metadata"]
            == params["include_quality"]
            == params["include_depth"]
            == "true"
        )
        measurement = params["measurement"]
        limit, offset = int(params["limit"]), int(params["offset"])
        row = dict.fromkeys(API_COLUMNS)
        row.update(
            time=params["start"].replace("+00:00", ".123456789Z"),
            sensor="sensor-" + "a" * 24,
            measurement=measurement,
            value=11.25,
            block="B North",
        )
        if measurement == "matric_potential_kpa":
            row.update(
                response_format="original_pair",
                checksum_status="not_present",
                potential_quality="unknown_first_field_units",
                temperature_quality="unknown_unit_and_incomplete_response",
            )
        return FakeHTTPResponse.from_json(
            {
                "source": "influxdb-standby",
                "start": params["start"],
                "stop": params["stop"],
                "measurement": measurement,
                "limit": limit,
                "offset": offset,
                "next_offset": limit if offset == 0 else None,
                "readings": [] if offset == 0 else [row, {**row, "block": None}],
            }
        )

    monkeypatch.setattr(exporter.api_capture, "urlopen", request)
    return requests


def test_filtered_csv_follows_empty_pages(exporter, readings_api, tmp_path):
    """Select soil moisture and a block across windows, retaining nanosecond times."""
    output = tmp_path / "public.csv"
    assert (
        exporter.main(
            [
                "export",
                "--start",
                "2026-08-01",
                "--stop",
                "2026-08-10",
                "--block",
                "b north",
                "--sensor-type",
                "soil-moisture",
                "--format",
                "csv",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    with output.open(newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == list(COLUMNS)
        rows = list(reader)
    assert len(rows) == 2
    assert [(r["time"], r["value"], r["block"], r["probe_channel"]) for r in rows] == [
        ("2026-08-01T00:00:00.123456789Z", "11.25", "B North", "2"),
        ("2026-08-08T00:00:00.123456789Z", "11.25", "B North", "2"),
    ]
    assert {r["measurement"] for r in readings_api} == {"soil_water_2"}
    assert [(r["start"][:10], r["stop"][:10]) for r in readings_api] == [
        ("2026-08-01", "2026-08-08"),
        ("2026-08-01", "2026-08-08"),
        ("2026-08-08", "2026-08-10"),
        ("2026-08-08", "2026-08-10"),
    ]


def test_default_all_and_schema(exporter, readings_api, tmp_path, capsys):
    """List live measurement keys and offline columns, then export every advertised key."""
    assert exporter.main(["list-measurements"]) == 0
    assert set(capsys.readouterr().out.splitlines()) == set(MEASUREMENTS)
    assert exporter.main(["list-columns"]) == 0
    assert tuple(capsys.readouterr().out.splitlines()) == COLUMNS
    output = tmp_path / "public.jsonl"
    assert (
        exporter.main(
            [
                "export",
                "--start",
                "2026-08-01T00:00:00-07:00",
                "--stop",
                "2026-08-02",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert {r["measurement"] for r in rows} == set(MEASUREMENTS)
    assert len(rows) == 6
    assert all(tuple(r) == COLUMNS for r in rows)
    assert all(r["time"].startswith("2026-08-01T07:00:00.") for r in rows)
    assert any(r["potential_quality"] == "unknown_first_field_units" for r in rows)


def test_submicrosecond_bound_fails_before_fetch(exporter, readings_api, tmp_path, capsys):
    """Reject an API timestamp that would lose precision as a query bound."""
    with pytest.raises(SystemExit) as error:
        exporter.main(
            [
                "export",
                "--start",
                "2026-08-01T00:00:00.123456789Z",
                "--stop",
                "2026-08-02",
                "--output",
                str(tmp_path / "public.jsonl"),
            ]
        )
    assert error.value.code == 2
    assert "six fractional digits" in capsys.readouterr().err
    assert readings_api == []


def test_failed_export_keeps_existing_file(exporter, readings_api, monkeypatch, tmp_path):
    """A second-page failure preserves the previous export and removes temporary output."""
    output = tmp_path / "public.csv"
    output.write_text("previous export\n")
    original = exporter.api_capture.urlopen

    def broken_request(req, timeout):
        if "offset=10000" in req.full_url:
            raise ValueError("bad second page")
        return original(req, timeout)

    monkeypatch.setattr(exporter.api_capture, "urlopen", broken_request)
    assert (
        exporter.main(
            [
                "export",
                "--start",
                "2026-08-01",
                "--stop",
                "2026-08-02",
                "--sensor-type",
                "soil_water_2",
                "--format",
                "csv",
                "--output",
                str(output),
            ]
        )
        == 1
    )
    assert output.read_text() == "previous export\n"
    assert list(tmp_path.iterdir()) == [output]


def _bounded_api(exporter, monkeypatch, body):
    """Serve ``body`` under an 8-byte response limit and return the recorded read sizes."""
    sizes = []

    class SizedResponse(FakeHTTPResponse):
        def read(self, size=-1):
            sizes.append(size)
            return super().read(size)

    monkeypatch.setattr(exporter.api_capture, "RESPONSE_LIMIT", 8)
    monkeypatch.setattr(
        exporter.api_capture, "urlopen", lambda request, timeout: SizedResponse(body)
    )
    return sizes


def test_api_accepts_a_body_that_exactly_fills_the_response_limit(exporter, monkeypatch):
    """Read one byte past the limit and accept a body of exactly the limit."""
    sizes = _bounded_api(exporter, monkeypatch, b'{"a": 1}')

    assert exporter.api_capture.request_json("https://api.invalid/measurements") == {"a": 1}
    assert sizes == [9]


def test_api_rejects_a_body_longer_than_the_response_limit(exporter, monkeypatch):
    """Read one byte past the limit, so an oversized body fails without a full read."""
    sizes = _bounded_api(exporter, monkeypatch, b'{"a": 10}')

    with pytest.raises(ValueError, match="exceeds 16 MiB"):
        exporter.api_capture.request_json("https://api.invalid/measurements")
    assert sizes == [9]


def test_snapshot_writes_map_and_legacy_shaped_csv(exporter, readings_api, tmp_path):
    """Build both public files from one filtered API read and index unnamed sensors."""
    output = tmp_path / "snapshot"
    assert (
        exporter.main(
            [
                "snapshot",
                "--start",
                "2026-08-01",
                "--stop",
                "2026-08-02",
                "--sensor-type",
                "soil-moisture",
                "--block",
                "B North",
                "--output-dir",
                str(output),
            ]
        )
        == 0
    )

    mapping = json.loads((output / "device_block_map.json").read_text())
    alias = "sensor-" + "a" * 24
    assert mapping["sources"]["start"] == "2026-08-01T00:00:00+00:00"
    assert mapping["sources"]["measurements"] == ["soil_water_2"]
    assert mapping["summary"]["reading_count"] == 1
    assert mapping["by_sensor"][alias]["measurements"] == ["soil_water_2"]
    assert mapping["by_sensor"][alias]["block"] == "B North"
    assert mapping["unresolved"] == [mapping["by_sensor"][alias]]
    assert mapping["by_dev_eui"] == {}

    with (output / "sensor-data.csv").open(newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames[:11] == [
            "timestamp",
            "device_name",
            "sensor_type",
            "block",
            "measurement",
            "value",
            "slope",
            "latitude",
            "longitude",
            "label",
            "altitude_asl_m",
        ]
        (row,) = reader
    assert row["timestamp"] == "2026-08-01T00:00:00.123456789Z"
    assert row["sensor"] == alias
    assert row["probe_channel"] == "2"
    assert row["device_name"] == ""
    assert len(readings_api) == 2


def test_snapshot_indexes_named_and_anonymous_sensors(exporter, monkeypatch, tmp_path):
    """Deduplicate sensors, keep deployment fields, and join the CSV by public alias."""
    output = tmp_path / "snapshot"
    soil = dict.fromkeys(API_COLUMNS)
    soil.update(
        time="2026-08-05T01:02:03.123456789Z",
        sensor="sensor-" + "b" * 24,
        measurement="soil_water",
        value=9.1,
        device_name="SE01-LS-3",
        dev_eui="ab12345678123456",
        block="B North",
        application_name="SE01-LS-3",
        latitude=38.1,
        longitude=-122.2,
    )
    temperature = {**soil, "measurement": "soil_temperature", "value": 16.0}
    purpleair = dict.fromkeys(API_COLUMNS)
    purpleair.update(
        time="2026-08-05T01:02:03Z",
        sensor="sensor-" + "c" * 24,
        measurement="purpleair_temperature_f",
        value=62.0,
    )
    rows = (soil, temperature, purpleair, soil)
    monkeypatch.setattr(
        exporter.api_capture,
        "list_measurements",
        lambda: sorted({row["measurement"] for row in rows}),
    )
    monkeypatch.setattr(exporter.api_capture, "capture_readings", lambda *args: iter(rows))

    assert (
        exporter.main(
            [
                "snapshot",
                "--start",
                "2026-08-05",
                "--stop",
                "2026-08-06",
                "--output-dir",
                str(output),
            ]
        )
        == 0
    )
    mapping = json.loads((output / "device_block_map.json").read_text())
    assert mapping["summary"]["reading_count"] == 4
    assert mapping["summary"]["observed_sensor_count"] == 2
    by_name = mapping["by_device_name"]["SE01-LS-3"]
    assert by_name["dev_eui"] == soil["dev_eui"]
    assert by_name["sensor_type"] == "SE01-LS"
    assert by_name["latitude"] == 38.1
    assert by_name["application_name"] == "SE01-LS-3"
    assert by_name["measurements"] == ["soil_temperature", "soil_water"]
    assert mapping["by_dev_eui"][soil["dev_eui"]]["device_name"] == soil["device_name"]
    assert [entry["device_name"] for entry in mapping["by_block"]["B North"]] == [
        soil["device_name"]
    ]
    assert mapping["unresolved"][0]["sensor"] == purpleair["sensor"]
    assert mapping["unresolved"][0]["sensor_type"] == "PurpleAir"
    with (output / "sensor-data.csv").open(newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert [(row["sensor"], row["sensor_type"]) for row in csv_rows] == [
        (soil["sensor"], "SE01-LS"),
        (soil["sensor"], "SE01-LS"),
        (purpleair["sensor"], "PurpleAir"),
        (soil["sensor"], "SE01-LS"),
    ]
    assert all(
        row["measurement"] in mapping["by_sensor"][row["sensor"]]["measurements"]
        for row in csv_rows
    )


def test_snapshot_failure_does_not_publish_partial_pair(exporter, monkeypatch, tmp_path):
    """A later read failure discards a staged CSV and leaves prior exports alone."""
    output = tmp_path / "snapshot"
    sibling = tmp_path / "existing"
    sibling.mkdir()
    (sibling / "device_block_map.json").write_text("previous map")
    reading = dict.fromkeys(COLUMNS)
    reading.update(
        time="2026-08-01T00:00:00Z",
        sensor="sensor-" + "e" * 24,
        measurement="temperature",
        value=15.0,
    )

    def broken_capture(*args):
        yield reading
        raise ValueError("bad second page")

    monkeypatch.setattr(exporter.api_capture, "list_measurements", lambda: ["temperature"])
    monkeypatch.setattr(exporter.api_capture, "capture_readings", broken_capture)
    assert exporter.main(["snapshot", "--output-dir", str(output)]) == 1
    assert not output.exists()
    assert exporter.main(["snapshot", "--output-dir", str(sibling)]) == 1
    assert (sibling / "device_block_map.json").read_text() == "previous map"
    assert list(tmp_path.iterdir()) == [sibling]


def test_device_map_preserves_probe_rows_from_public_inventory(
    exporter, monkeypatch, tmp_path
):
    """The scoped field map retains probe coordinates and drops old private EUI hints."""
    quad = {
        "device_name": "SE0X-LS-1",
        "dev_eui": "1234567890abcdef",
        "application_name": "SE0X-LS",
        "block": "P",
        "label": "Soil Sensor (Quad) - P",
        "longitude": -122.898494148,
        "altitude_asl_m": 37.656,
        "eui_hint": "90abcdef",
    }
    pulse = {"device_name": "Renamed pulse counter", "dev_eui": "24e124136f206762"}
    probes_in_map = [
        {**quad, "label": f"{quad['label']} Sensor {channel}", "latitude": lat}
        for channel, lat in enumerate(
            (38.462125325, 38.462136219, 38.462157919, 38.462168288), 1
        )
    ]
    included = [quad, *probes_in_map]
    original = {
        "sources": {"gis_csv": "gis/data/IHV Sensors.csv"},
        "summary": {
            "live_device_count": 2,
            "resolved_count": 6,
            "unresolved_count": 1,
            "block_count": 2,
        },
        "by_device_name": {quad["device_name"]: quad, pulse["device_name"]: pulse},
        "by_dev_eui": {quad["dev_eui"]: quad, pulse["dev_eui"]: pulse},
        "by_block": {"P": included, "UNASSIGNED": [pulse]},
        "devices": [pulse, *included],
        "unresolved": [
            {"device_name": "RAK12027 Earthquake Sensor"},
            {"device_name": "Inventory placeholder", "eui_hint": "24e124136f206762"},
        ],
    }
    requests = []

    def read_inventory(request, timeout):
        assert not request.has_header("Authorization")
        requests.append(urlsplit(request.full_url))
        return FakeHTTPResponse.from_json(original)

    monkeypatch.setattr(exporter.api_capture, "urlopen", read_inventory)
    device_map = tmp_path / "device_block_map.json"
    assert exporter.main(["device-map", "--output", str(device_map)]) == 0
    assert len(requests) == 1
    assert all(
        request.hostname == "gitlab.nrp-nautilus.io"
        and request.path.endswith("/sensors%2Fdata%2Fdevice_block_map.json/raw")
        and parse_qs(request.query) == {"ref": ["main"]}
        for request in requests
    )

    payload = device_map.read_text()
    assert '"eui_hint"' not in payload
    mapping = json.loads(payload)
    assert mapping.keys() == original.keys()
    assert mapping["sources"] == original["sources"]
    assert mapping["summary"] == {
        "live_device_count": 1,
        "resolved_count": 5,
        "unresolved_count": 1,
        "block_count": 1,
    }
    public_devices = [
        {key: value for key, value in row.items() if key != "eui_hint"} for row in included
    ]
    assert mapping["devices"] == public_devices
    assert mapping["unresolved"] == [{"device_name": "Inventory placeholder"}]
    assert mapping["by_device_name"] == {quad["device_name"]: public_devices[0]}
    assert mapping["by_dev_eui"] == {quad["dev_eui"]: public_devices[0]}
    assert mapping["by_block"] == {"P": public_devices}


@pytest.mark.parametrize("bad_field,bad_value", [("dev_eui", None), ("latitude", "unknown")])
def test_probe_export_rejects_unusable_locations(
    exporter, monkeypatch, tmp_path, capsys, bad_field, bad_value
):
    """Keep the prior CSV if a numbered probe lacks a join key or surveyed position."""
    probe = {
        "device_name": "SE0X-LS-1",
        "dev_eui": "1234567890abcdef",
        "application_name": "SE0X-LS",
        "label": "Soil Sensor (Quad) - P Sensor 1",
        "latitude": 38.4,
        "longitude": -122.8,
    }
    probe[bad_field] = bad_value
    monkeypatch.setattr(
        exporter.device_inventory, "load_device_map", lambda: {"devices": [probe]}
    )
    reading = dict.fromkeys(API_COLUMNS)
    reading.update(
        time="2026-08-25T00:00:00Z",
        sensor="sensor-" + "c" * 24,
        dev_eui="1234567890abcdef",
        measurement="soil_water_1",
        value=10.2,
    )
    monkeypatch.setattr(exporter.api_capture, "list_measurements", lambda: ["soil_water_1"])
    monkeypatch.setattr(
        exporter.api_capture, "capture_readings", lambda *args: iter([reading])
    )
    output = tmp_path / "readings.csv"
    output.write_text("previous export\n")

    assert (
        exporter.main(
            [
                "export",
                "--start",
                "2026-08-25",
                "--stop",
                "2026-08-26",
                "--format",
                "csv",
                "--output",
                str(output),
            ]
        )
        == 1
    )
    assert bad_field in capsys.readouterr().err
    assert output.read_text() == "previous export\n"
    assert list(tmp_path.iterdir()) == [output]


def test_reading_exports_include_surveyed_quad_probe_locations(
    exporter, monkeypatch, tmp_path
):
    """Join positions by DevEUI and channel in CSV, JSON Lines, and the sample map."""
    reading = dict.fromkeys(API_COLUMNS)
    reading.update(
        time="2026-08-25T00:00:00.123456789Z",
        sensor="sensor-" + "a" * 24,
        measurement="soil_water_1",
        value=10.2,
        device_name="SE0X-LS-1",
        dev_eui="1234567890abcdef",
        application_name="SE0X-LS",
        block="P",
        latitude=38.46,
        longitude=-122.89,
        altitude_asl_m=39.0,
    )
    channel_2 = {**reading, "measurement": "soil_temperature_2", "value": 18.1}
    unmatched = {**reading, "measurement": "soil_water_3"}
    rows = (reading, channel_2, unmatched)
    inventory_rows = [
        {
            "device_name": "SE0X-LS-1",
            "dev_eui": "1234567890ABCDEF",
            "application_name": "SE0X-LS",
            "label": f"Soil Sensor (Quad) - P Sensor {channel}",
            "latitude": lat,
            "longitude": longitude,
            "altitude_asl_m": altitude,
        }
        for channel, lat, longitude, altitude in (
            (1, 38.461, -122.891, 37.1),
            (2, 38.462, -122.892, 37.2),
        )
    ]
    inventory_calls = []

    def inventory():
        inventory_calls.append("lookup")
        return {"devices": inventory_rows}

    monkeypatch.setattr(exporter.device_inventory, "load_device_map", inventory)
    monkeypatch.setattr(
        exporter.api_capture,
        "list_measurements",
        lambda: sorted({row["measurement"] for row in rows}),
    )
    monkeypatch.setattr(exporter.api_capture, "capture_readings", lambda *args: iter(rows))
    dates = ["--start", "2026-08-25", "--stop", "2026-08-26"]
    csv_path = tmp_path / "readings.csv"
    jsonl_path = tmp_path / "readings.jsonl"
    snapshot = tmp_path / "snapshot"

    for extension, output in (("csv", csv_path), ("jsonl", jsonl_path)):
        assert (
            exporter.main(["export", *dates, "--format", extension, "--output", str(output)])
            == 0
        )
    assert exporter.main(["snapshot", *dates, "--output-dir", str(snapshot)]) == 0
    assert inventory_calls == ["lookup"] * 3
    placement = ("probe_latitude", "probe_longitude", "probe_altitude_asl_m")
    expected = [(38.461, -122.891, 37.1), (38.462, -122.892, 37.2), (None, None, None)]
    for path in (csv_path, snapshot / "sensor-data.csv"):
        with path.open(newline="") as handle:
            values = list(csv.DictReader(handle))
        assert [
            tuple(float(row[key]) if row[key] else None for key in placement) for row in values
        ] == expected
        assert {row["latitude"] for row in values} == {"38.46"}

    json_rows = [json.loads(line) for line in jsonl_path.read_text().splitlines()]
    assert [tuple(row[key] for key in placement) for row in json_rows] == expected
    assert [row["probe_channel"] for row in json_rows] == [1, 2, 3]
    assert {row["latitude"] for row in json_rows} == {38.46}
    json_map = json.loads((snapshot / "device_block_map.json").read_text())
    assert [
        tuple(probe[key] for key in placement) for probe in json_map["probe_locations"]
    ] == expected[:2]
    assert [
        (probe["sensor"], probe["probe_channel"]) for probe in json_map["probe_locations"]
    ] == [
        (reading["sensor"], 1),
        (reading["sensor"], 2),
    ]
