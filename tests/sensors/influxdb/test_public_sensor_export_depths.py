"""Exercise the probe depth column of the standalone public sensor exporter."""

import csv
import json

from sensors.inventory import probe_depths
from sensors.influxdb.public_readings import PublicReadingsContract
from tests.support.sensor_export_test_support import exporter as exporter


def test_reading_exports_keep_the_api_depth_of_each_reading(exporter, monkeypatch, tmp_path):
    """Export and snapshot rows keep the API depth, and the export reads no depth file."""
    reading = dict.fromkeys(PublicReadingsContract(True, True, True).columns)
    reading.update(
        time="2027-03-01T17:29:59.999999999Z",
        sensor="sensor-" + "a" * 24,
        measurement="soil_water_2",
        value=10.2,
        device_name="SE0X-LS-1",
        dev_eui="a84041d7245dcd90",
        application_name="SE0X-LS",
        block="P",
        depth_cm=45.72,
    )
    # The API answers depth from the record in its image, so the export copies its value.
    rows = (
        reading,
        {**reading, "time": "2027-03-01T17:30:00Z", "depth_cm": 30.48},
        {**reading, "measurement": "battery_voltage", "depth_cm": None},
    )

    def no_depth_file(*_args: object) -> None:
        """Fail if the export reads the local depth record."""
        raise AssertionError("The export must use the API depth.")

    monkeypatch.setattr(probe_depths, "load_probe_depths", no_depth_file)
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

    expected = [45.72, 30.48, None]
    json_rows = [json.loads(line) for line in jsonl_path.read_text().splitlines()]
    assert [row["depth_cm"] for row in json_rows] == expected
    for path in (csv_path, snapshot / "sensor-data.csv"):
        with path.open(newline="") as handle:
            values = [row["depth_cm"] for row in csv.DictReader(handle)]
        assert [float(value) if value else None for value in values] == expected
