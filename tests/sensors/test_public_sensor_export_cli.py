"""Exercise the standalone public sensor exporter with a controlled API."""

import csv
import importlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.influxdb.public_readings import PublicReadingsContract

SCRIPT_DIR = Path(__file__).resolve().parents[2] / "sensors/sensor-exports"
COLUMNS = (*PublicReadingsContract(True, True).columns, "probe_channel")
MEASUREMENTS = ["soil_water_2", "matric_potential_kpa", "temperature"]


@pytest.fixture
def exporter(monkeypatch):
    """Load the repository CLI with its local capture script."""
    monkeypatch.syspath_prepend(str(SCRIPT_DIR))
    return importlib.import_module("export_readings")


@pytest.fixture
def readings_api(monkeypatch, exporter):
    """Return the live catalog shape and a sparse, paginated public response."""
    requests = []

    class Response:
        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def read(self, size):
            return json.dumps(self.data).encode()

    def request(req, timeout):
        assert not req.has_header("Authorization")
        url = urlsplit(req.full_url)
        if url.path.endswith("/measurements"):
            return Response({"measurements": MEASUREMENTS})
        params = {key: values[0] for key, values in parse_qs(url.query).items()}
        requests.append(params)
        assert params["include_metadata"] == params["include_quality"] == "true"
        measurement = params["measurement"]
        limit, offset = int(params["limit"]), int(params["offset"])
        row = dict.fromkeys(COLUMNS[:-1])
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
        return Response(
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
    soil = dict.fromkeys(COLUMNS[:-1])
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
    purpleair = dict.fromkeys(COLUMNS[:-1])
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
