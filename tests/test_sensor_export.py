"""Exercise public sensor selection and portable export files."""

from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
from openpyxl import load_workbook
from influxdb_client.client.flux_table import FluxRecord

from dashboard.influxdb import sensor_export as export


def test_public_export_combines_filters_without_private_credentials(monkeypatch):
    catalog = pd.DataFrame(
        [
            {"device_name": "one", "sensor_type": "soil", "block": "P"},
            {"device_name": "two", "sensor_type": "soil", "block": "Cc"},
            {"device_name": "three", "sensor_type": "air", "block": "P"},
        ]
    )
    monkeypatch.setattr(export, "sensor_catalog", lambda: catalog)
    monkeypatch.setenv("INFLUXDB_TOKEN", "private-token-must-not-be-used")
    factory = MagicMock()
    query_api = factory.return_value.__enter__.return_value.query_api.return_value
    query_api.query_stream.return_value = [
        FluxRecord(
            0,
            {
                "_time": datetime(2026, 9, 8, 10, tzinfo=timezone.utc),
                "device_name": "one",
                "_measurement": "moisture",
                "_value": 23.5,
            },
        )
    ]
    monkeypatch.setattr(export, "InfluxDBClient", factory)
    result = export.load_sensor_export(
        export.ExportFilters(
            start="2026-09-08T00:00:00Z",
            stop="2026-09-09T00:00:00Z",
            sensor_types=("soil",),
            blocks=("P",),
            measurements=("moisture",),
        )
    )
    query = query_api.query_stream.call_args.kwargs["query"]
    assert 'set: ["one"]' in query
    assert 'set: ["moisture"]' in query
    assert 'stop: time(v: "2026-09-09T00:00:00+00:00")' in query
    assert factory.call_args.kwargs["token"] == export.PUBLIC_READ_TOKEN
    assert factory.call_args.kwargs["url"] == export.DEFAULT_URL
    assert result.iloc[0].to_dict() == {
        "timestamp": pd.Timestamp("2026-09-08T10:00:00Z"),
        "device_name": "one",
        "sensor_type": "soil",
        "block": "P",
        "measurement": "moisture",
        "value": 23.5,
    }


@pytest.mark.parametrize(
    "start,stop",
    [
        ("2026-09-09T00:00:00Z", "2026-09-08T00:00:00Z"),
        ("2026-09-08T00:00:00Z", "2026-09-08T00:00:00Z"),
        ("2026-09-08T00:00:00", "2026-09-09T00:00:00Z"),
        ("2026-09-08 |> drop()", "2026-09-09T00:00:00Z"),
    ],
)
def test_invalid_dates_fail_before_network(monkeypatch, start, stop):
    factory = MagicMock(side_effect=AssertionError("network used"))
    monkeypatch.setattr(export, "InfluxDBClient", factory)
    with pytest.raises(ValueError):
        export.load_sensor_export(export.ExportFilters(start, stop))


def test_unknown_filter_does_not_export_the_whole_fleet():
    with pytest.raises(ValueError, match="No fleet devices"):
        export.load_sensor_export(
            export.ExportFilters(
                "2026-09-08T00:00:00Z", "2026-09-09T00:00:00Z", blocks=("unknown",)
            )
        )


def test_catalog_uses_current_blocks_and_groups_soil_devices():
    catalog = export.sensor_catalog().set_index("device_name")
    assert "EM300-DI" not in catalog.index
    assert catalog.loc["EM500-CO2-915M-1", "block"] == "P"
    assert catalog.loc["SE01-LS-1", "sensor_type"] == "SE01-LS"


@pytest.mark.parametrize("suffix", ["csv", "json", "xlsx"])
def test_export_formats_preserve_values_and_existing_files(tmp_path: Path, suffix):
    frame = pd.DataFrame(
        [
            [
                datetime(2026, 9, 8, tzinfo=timezone.utc),
                "one",
                "soil",
                "P",
                "temperature",
                23.5,
            ],
            [datetime(2026, 9, 8, tzinfo=timezone.utc), "one", "soil", None, "raw", "=1+1"],
        ],
        columns=export.COLUMNS,
    )
    path = export.write_sensor_export(frame, tmp_path / f"observations.{suffix}")
    if suffix == "json":
        rows = json.loads(path.read_text())
        assert rows[0]["value"] == 23.5
        assert rows[1]["block"] is None
        assert rows[1]["value"] == "=1+1"
        assert rows[0]["timestamp"] == "2026-09-08T00:00:00+00:00"
    elif suffix == "csv":
        saved = pd.read_csv(path)
        assert saved.iloc[1]["value"] == "=1+1"
        assert saved.iloc[0]["timestamp"] == "2026-09-08T00:00:00+00:00"
    else:
        with path.open("rb") as stream:
            workbook = load_workbook(stream)
            sheet = workbook["sensor_data"]
            assert sheet["A2"].value == "2026-09-08T00:00:00+00:00"
            assert sheet["F2"].value == 23.5
            assert sheet["F3"].value == "=1+1"
            assert sheet["F3"].data_type == "s"
            workbook.close()
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        export.write_sensor_export(frame, path)
    assert path.read_bytes() == before


def test_empty_exports_keep_the_column_contract(tmp_path: Path):
    frame = pd.DataFrame(columns=export.COLUMNS)
    csv_path = export.write_sensor_export(frame, tmp_path / "empty.csv")
    json_path = export.write_sensor_export(frame, tmp_path / "empty.json")
    assert pd.read_csv(csv_path).columns.tolist() == export.COLUMNS
    assert json.loads(json_path.read_text()) == []
