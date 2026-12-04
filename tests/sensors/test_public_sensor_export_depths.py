"""Exercise the probe depth column of the standalone public sensor exporter."""

import csv
import json

from sensors.influxdb import probe_depths
from sensors.influxdb.public_readings import PublicReadingsContract
from tests.support.sensor_export_test_support import exporter as exporter


def test_reading_exports_give_each_probe_reading_the_depth_at_its_time(
    exporter, monkeypatch, tmp_path
):
    """Export and snapshot rows carry the depth of each probe reading at its time."""
    reading = dict.fromkeys(PublicReadingsContract(True, True).columns)
    reading.update(
        time="2027-03-01T17:29:59.999999999Z",
        sensor="sensor-" + "a" * 24,
        measurement="soil_water_2",
        value=10.2,
        device_name="SE0X-LS-1",
        dev_eui="A84041D7245DCD90",
        application_name="SE0X-LS",
        block="P",
    )
    teros = {
        **reading,
        "sensor": "sensor-" + "d" * 24,
        "device_name": "SDI-12-LS-US915-1",
        "dev_eui": "a8404111f05c5ef9",
    }
    rows = (
        reading,
        {**reading, "time": "2027-03-01T17:30:00Z"},
        {**reading, "measurement": "soil_water_1"},
        {
            **reading,
            "sensor": "sensor-" + "c" * 24,
            "device_name": "SE01-LS-1",
            "dev_eui": "a8404169155dcab2",
            "measurement": "soil_temperature",
        },
        {**teros, "measurement": "matric_potential_kpa"},
        {**teros, "measurement": "battery_voltage"},
        {**reading, "dev_eui": None, "sensor": "sensor-" + "b" * 24},
    )
    history = {
        "unit": "cm",
        "probes": [
            {
                "dev_eui": "a84041d7245dcd90",
                "probe_channel": 2,
                "changes": [
                    {"effective_from": None, "depth_cm": 45.72},
                    {"effective_from": "2027-03-01T17:30:00Z", "depth_cm": 30.48},
                ],
            },
            *(
                {
                    "dev_eui": eui,
                    "probe_channel": 0,
                    "changes": [{"effective_from": None, "depth_cm": depth}],
                }
                for eui, depth in (("a8404169155dcab2", 40.0), ("a8404111f05c5ef9", 50.0))
            ),
        ],
    }
    monkeypatch.setattr(
        probe_depths, "load_probe_depths", lambda: probe_depths.parse_probe_depths(history)
    )
    monkeypatch.setattr(exporter.device_inventory, "load_device_map", lambda: {"devices": []})
    monkeypatch.setattr(
        exporter.api_capture,
        "list_measurements",
        lambda: sorted({row["measurement"] for row in rows}),
    )
    monkeypatch.setattr(exporter.api_capture, "capture_readings", lambda *args: iter(rows))
    dates = ["--start", "2027-03-01", "--stop", "2027-03-02"]
    jsonl_path = tmp_path / "readings.jsonl"
    csv_path = tmp_path / "readings.csv"
    snapshot = tmp_path / "snapshot"
    for extension, output in (("jsonl", jsonl_path), ("csv", csv_path)):
        assert (
            exporter.main(["export", *dates, "--format", extension, "--output", str(output)])
            == 0
        )
    assert exporter.main(["snapshot", *dates, "--output-dir", str(snapshot)]) == 0

    expected = [45.72, 30.48, None, 40.0, 50.0, None, None]
    json_rows = [json.loads(line) for line in jsonl_path.read_text().splitlines()]
    assert [row["depth_cm"] for row in json_rows] == expected
    for path in (csv_path, snapshot / "sensor-data.csv"):
        with path.open(newline="") as handle:
            values = [row["depth_cm"] for row in csv.DictReader(handle)]
        assert [float(value) if value else None for value in values] == expected
