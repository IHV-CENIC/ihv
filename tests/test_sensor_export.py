"""Exercise public sensor selection and portable export files."""

from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
from openpyxl import load_workbook
import csv
import io

from sensors.influxdb import sensor_export as export


def native_csv(points):
    """Supply database CSV annotations for distinct native tables."""
    lines = []
    for i, (kind, value, application, timestamp) in enumerate(points):
        lines.extend(
            [
                [
                    "#datatype",
                    "string",
                    "long",
                    "dateTime:RFC3339",
                    kind,
                    "string",
                    "string",
                    "string",
                    "string",
                ],
                ["#group", "false", "false", "false", "false", "true", "true", "true", "true"],
                ["#default", "_result", "", "", "", "", "", "", ""],
                [
                    "",
                    "result",
                    "table",
                    "_time",
                    "_value",
                    "_field",
                    "_measurement",
                    "device_name",
                    "application_name",
                ],
                ["", "", str(i), timestamp, value, "value", "moisture", "one", application],
            ]
        )
    return iter(lines)


def test_native_export_retains_identity_types_and_nanoseconds(monkeypatch):
    catalog = pd.DataFrame([{"device_name": "one", "sensor_type": "soil", "block": "Cc"}])
    for column in export.METADATA_COLUMNS:
        catalog[column] = None
    monkeypatch.setattr(export, "sensor_catalog", lambda: catalog)
    factory = MagicMock()
    api = factory.return_value.__enter__.return_value.query_api.return_value
    api.query_csv.return_value = native_csv(
        [
            ("double", "23.5", "SDI-12-LB", "2026-03-15T00:00:00.123456789Z"),
            ("double", "23.5", "SDI-12-LS", "2026-03-15T00:00:00.123456789Z"),
            ("long", "9007199254740993", "SDI-12-LS", "2026-03-15T00:01:00Z"),
            ("string", "0.0 14.0\nraw response", "SDI-12-LS", "2026-03-15T00:02:00Z"),
            ("boolean", "false", "SDI-12-LS", "2026-03-15T00:03:00Z"),
        ]
    )
    monkeypatch.setattr(export, "InfluxDBClient", factory)
    result = export.load_sensor_export(
        export.ExportFilters("2026-03-15T00:00:00Z", "2026-03-15T01:00:00Z")
    )
    assert len(result) == 5
    assert result.iloc[0].timestamp.isoformat() == "2026-03-15T00:00:00.123456789+00:00"
    assert result.iloc[:2].source_tags_json.nunique() == 2
    assert result.iloc[2].value == 9007199254740993
    assert isinstance(result.iloc[2].value, int)
    assert result.value_type.tolist() == ["double", "double", "long", "string", "boolean"]
    assert result.iloc[3].value == "0.0 14.0\nraw response"
    assert result.iloc[4].value is False
    assert json.loads(result.iloc[0].source_tags_json) == {
        "application_name": "SDI-12-LB",
        "device_name": "one",
    }


def test_native_csv_rejects_error_tables_and_incomplete_records():
    with pytest.raises(ValueError, match="error table"):
        list(
            export._native_records(iter([["", "error", "reference"], ["", "bad query", "x"]]))
        )
    lines = list(native_csv([("double", "1", "soil", "2026-03-15T00:00:00Z")]))
    lines[-1].pop()
    with pytest.raises(ValueError, match="incomplete record"):
        list(export._native_records(iter(lines)))
    with pytest.raises(ValueError, match="annotations"):
        list(export._native_records(iter(lines[3:])))


def test_native_csv_handles_quoted_tags_and_raw_strings():
    lines = list(
        native_csv([("string", "0.0 14.0\n=raw", 'soil,"two"', "2026-03-15T00:00:00Z")])
    )
    stream = io.StringIO()
    csv.writer(stream).writerows(lines)
    result = list(export._native_records(csv.reader(io.StringIO(stream.getvalue()))))
    assert result[0]["value"] == "0.0 14.0\n=raw"
    assert json.loads(result[0]["source_tags_json"])["application_name"] == 'soil,"two"'


def test_public_export_combines_filters_without_private_credentials(monkeypatch):
    catalog = pd.DataFrame(
        [
            {"device_name": "one", "sensor_type": "soil", "block": "P"},
            {"device_name": "two", "sensor_type": "soil", "block": "Cc"},
            {"device_name": "three", "sensor_type": "air", "block": "P"},
        ]
    )
    for column in export.METADATA_COLUMNS:
        catalog[column] = None
    catalog.loc[0, "slope"] = "upslope"
    catalog.loc[0, "latitude"] = 38.461576282
    monkeypatch.setattr(export, "sensor_catalog", lambda: catalog)
    monkeypatch.setenv("INFLUXDB_TOKEN", "private-token-must-not-be-used")
    factory = MagicMock()
    query_api = factory.return_value.__enter__.return_value.query_api.return_value
    query_api.query_csv.return_value = native_csv(
        [
            ("double", "23.5", "SE01-LS", "2026-09-08T10:00:00Z"),
        ]
    )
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
    query = query_api.query_csv.call_args.kwargs["query"]
    assert "keep(columns" not in query
    assert query_api.query_csv.call_args.kwargs["dialect"].date_time_format == "RFC3339Nano"
    assert 'r["device_name"] == "one"' in query
    assert 'r["_measurement"] == "moisture"' in query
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
        "slope": "upslope",
        "latitude": 38.461576282,
        "longitude": None,
        "label": None,
        "altitude_asl_m": None,
        "value_type": "double",
        "source_tags_json": '{"application_name":"SE01-LS","device_name":"one"}',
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
    entry = json.loads(export.CATALOG_PATH.read_text())["by_device_name"]["EM500-CO2-915M-1"]
    for column in export.METADATA_COLUMNS:
        assert catalog.loc["EM500-CO2-915M-1", column] == entry[column]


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
                "upslope",
                38.461576282,
                -122.898458759,
                "CO₂ Sensor - P",
                40.171,
                "double",
                '{"device_name":"one"}',
            ],
            [
                datetime(2026, 9, 8, tzinfo=timezone.utc),
                "one",
                "soil",
                None,
                "raw",
                "=1+1",
                None,
                None,
                None,
                None,
                None,
                "string",
                '{"device_name":"one"}',
            ],
        ],
        columns=export.COLUMNS,
    )
    path = export.write_sensor_export(frame, tmp_path / f"observations.{suffix}")
    if suffix == "json":
        rows = json.loads(path.read_text())
        assert rows[0]["value"] == 23.5
        assert rows[0]["altitude_asl_m"] == 40.171
        assert rows[0]["latitude"] == 38.461576282
        assert rows[1]["altitude_asl_m"] is None
        assert rows[1]["block"] is None
        assert rows[1]["value"] == "=1+1"
        assert rows[0]["timestamp"] == "2026-09-08T00:00:00+00:00"
    elif suffix == "csv":
        saved = pd.read_csv(path)
        assert saved.iloc[0]["longitude"] == -122.898458759
        assert saved.iloc[0]["label"] == "CO₂ Sensor - P"
        assert saved.iloc[1]["value"] == "=1+1"
        assert saved.iloc[0]["timestamp"] == "2026-09-08T00:00:00+00:00"
    else:
        with path.open("rb") as stream:
            workbook = load_workbook(stream)
            sheet = workbook["sensor_data"]
            assert sheet["A2"].value == "2026-09-08T00:00:00+00:00"
            assert sheet["F2"].value == 23.5
            assert sheet["K2"].value == 40.171
            assert sheet["G2"].value == "upslope"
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


def test_selected_formats_split_excel_without_losing_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "EXCEL_MAX_OBSERVATIONS", 2)
    frame = pd.DataFrame(
        [
            {"timestamp": datetime(2026, 9, 8, tzinfo=timezone.utc), "value": n}
            for n in range(5)
        ]
    ).reindex(columns=export.COLUMNS)
    paths = export.write_sensor_exports(frame, tmp_path, ("json", "xlsx"))
    assert [p.name for p in paths] == [
        "sensor-data.json",
        "sensor-data-part-001.xlsx",
        "sensor-data-part-002.xlsx",
        "sensor-data-part-003.xlsx",
    ]
    assert not (tmp_path / "sensor-data.csv").exists()
    values = []
    for path, count in zip(paths[1:], [2, 2, 1], strict=True):
        workbook = load_workbook(path, read_only=True)
        rows = list(workbook.active.values)
        assert list(rows[0]) == export.COLUMNS
        assert len(rows) == count + 1
        values.extend(row[5] for row in rows[1:])
        workbook.close()
    assert values == list(range(5))
    before = paths[0].read_bytes()
    with pytest.raises(FileExistsError):
        export.write_sensor_exports(frame, tmp_path, ("csv", "json", "xlsx"))
    assert paths[0].read_bytes() == before
    assert not (tmp_path / "sensor-data.csv").exists()


@pytest.mark.parametrize("count", [0, 2])
def test_excel_at_limit_and_empty_use_one_workbook(tmp_path, monkeypatch, count):
    monkeypatch.setattr(export, "EXCEL_MAX_OBSERVATIONS", 2)
    frame = pd.DataFrame(index=range(count), columns=export.COLUMNS)
    paths = export.write_sensor_exports(frame, tmp_path, ("xlsx",))
    assert [p.name for p in paths] == ["sensor-data.xlsx"]
    workbook = load_workbook(paths[0], read_only=True)
    assert len(list(workbook.active.values)) == count + 1
    workbook.close()


@pytest.mark.parametrize("formats", [(), ("csv", "csv"), ("pdf",), "csv"])
def test_invalid_formats_write_nothing(tmp_path, formats):
    with pytest.raises(ValueError):
        export.write_sensor_exports(pd.DataFrame(columns=export.COLUMNS), tmp_path, formats)
    assert not list(tmp_path.iterdir())


def test_metadata_filters_select_exact_device_with_inclusive_ranges(monkeypatch):
    factory = MagicMock()
    api = factory.return_value.__enter__.return_value.query_api.return_value
    api.query_csv.return_value = []
    monkeypatch.setattr(export, "InfluxDBClient", factory)
    export.load_sensor_export(
        export.ExportFilters(
            "2026-09-08T00:00:00Z",
            "2026-09-09T00:00:00Z",
            slopes=("upslope",),
            labels=("CO₂ Sensor - P",),
            latitude_range=(38.461576282, 38.461576282),
            longitude_range=(-122.898458759, -122.898458759),
            altitude_asl_m_range=(40.171, 40.171),
        )
    )
    assert 'r["device_name"] == "EM500-CO2-915M-1"' in api.query_csv.call_args.kwargs["query"]


@pytest.mark.parametrize("bounds", [(2, 1), (float("nan"), 1), (0, float("inf")), (1,)])
def test_invalid_metadata_ranges_fail_before_network(monkeypatch, bounds):
    monkeypatch.setattr(export, "InfluxDBClient", MagicMock(side_effect=AssertionError))
    with pytest.raises(ValueError, match="range"):
        export.load_sensor_export(
            export.ExportFilters(
                "2026-09-08T00:00:00Z",
                "2026-09-09T00:00:00Z",
                latitude_range=bounds,
            )
        )


def test_long_export_writes_batches_and_splits_excel(tmp_path, monkeypatch):
    from dataclasses import replace
    from datetime import timedelta

    filters = export.ExportFilters("2026-01-01T00:00:00-08:00", "2026-09-01T00:00:00-07:00")
    calls = []

    def load(selection):
        start = export.parse_aware_rfc3339_utc(selection.start)
        stop = export.parse_aware_rfc3339_utc(selection.stop)
        assert stop - start <= timedelta(days=1)
        calls.append((start, stop))
        return pd.DataFrame([dict(timestamp=start, value=len(calls))]).reindex(
            columns=export.COLUMNS
        )

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    monkeypatch.setattr(export, "EXCEL_MAX_OBSERVATIONS", 100)
    result = export.export_sensor_selection(
        filters, tmp_path / "full", ("csv", "json", "xlsx")
    )
    assert result.observations == 243
    assert calls[0][0].isoformat() == "2026-01-01T08:00:00+00:00"
    assert calls[-1][1].isoformat() == "2026-09-01T07:00:00+00:00"
    assert all(a[1] == b[0] for a, b in zip(calls, calls[1:]))
    assert pd.read_csv(tmp_path / "full/sensor-data.csv")["value"].tolist() == list(
        range(1, 244)
    )
    assert len(json.loads((tmp_path / "full/sensor-data.json").read_text())) == 243
    excel_parts = sorted((tmp_path / "full").glob("*.xlsx"))
    assert len(excel_parts) == 3
    excel_values = []
    for part in excel_parts:
        workbook = load_workbook(part, read_only=True)
        excel_values.extend(
            row[5] for row in workbook.active.iter_rows(min_row=2, values_only=True)
        )
        workbook.close()
    assert excel_values == list(range(1, 244))
    assert len(result.preview) == 20
    with pytest.raises(FileExistsError):
        export.export_sensor_selection(replace(filters), tmp_path / "full")


def test_failed_batch_never_publishes_partial_export(tmp_path, monkeypatch):
    def batches(*args, **kwargs):
        yield pd.DataFrame(
            [dict(timestamp=pd.Timestamp("2026-01-01T00:00Z"), value=1)]
        ).reindex(columns=export.COLUMNS)
        raise RuntimeError("query failed")

    monkeypatch.setattr(export, "iter_sensor_export", batches)
    with pytest.raises(RuntimeError, match="query failed"):
        export.export_sensor_selection(
            export.ExportFilters("2026-01-01T00:00Z", "2026-09-01T00:00Z"), tmp_path / "failed"
        )
    assert not (tmp_path / "failed").exists()
    assert list(tmp_path.iterdir()) == []


def test_timeout_subdivision_has_no_duplicates(monkeypatch):
    from influxdb_client.rest import ApiException
    from datetime import timedelta

    successful = []

    def load(filters):
        left = export.parse_aware_rfc3339_utc(filters.start)
        right = export.parse_aware_rfc3339_utc(filters.stop)
        if right - left > timedelta(hours=6):
            raise ApiException(status=504)
        successful.append((left, right))
        return pd.DataFrame([dict(timestamp=left, value=1)]).reindex(columns=export.COLUMNS)

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    result = export.load_sensor_export(
        export.ExportFilters("2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z")
    )
    assert len(result) == 4
    assert result.timestamp.is_unique
    assert all(a[1] == b[0] for a, b in zip(successful, successful[1:]))


@pytest.mark.parametrize("status,expected_calls", [(401, 1), (504, 1)])
def test_short_failed_request_stops(monkeypatch, status, expected_calls):
    from influxdb_client.rest import ApiException

    loader = MagicMock(side_effect=ApiException(status=status))
    monkeypatch.setattr(export, "_load_sensor_interval", loader)
    with pytest.raises(ApiException):
        export.load_sensor_export(
            export.ExportFilters("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")
        )
    assert loader.call_count == expected_calls


def test_streaming_empty_and_formula_values(tmp_path, monkeypatch):
    empty = pd.DataFrame(columns=export.COLUMNS)
    monkeypatch.setattr(export, "iter_sensor_export", lambda _: iter([empty]))
    result = export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "empty",
        ("csv", "json", "xlsx"),
    )
    assert result.observations == 0
    assert json.loads((tmp_path / "empty/sensor-data.json").read_text()) == []
    assert pd.read_csv(tmp_path / "empty/sensor-data.csv").empty
    frame = pd.DataFrame(
        [dict(timestamp=pd.Timestamp("2026-01-01T00:00Z"), value="=1+1")]
    ).reindex(columns=export.COLUMNS)
    monkeypatch.setattr(export, "iter_sensor_export", lambda _: iter([frame]))
    export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "formula",
        ("xlsx",),
    )
    workbook = load_workbook(tmp_path / "formula/sensor-data.xlsx")
    assert workbook.active["F2"].data_type == "s"
    workbook.close()


def test_export_progress_reports_estimate_then_publication(tmp_path, monkeypatch):
    events = []
    target = tmp_path / "progress"

    def load(selection):
        left = export.parse_aware_rfc3339_utc(selection.start)
        count = {1: 10, 2: 0, 3: 5}[left.day]
        return pd.DataFrame([dict(timestamp=left, value=i) for i in range(count)]).reindex(
            columns=export.COLUMNS
        )

    def status(state):
        events.append(state)
        if state.phase == "complete":
            assert (target / "sensor-data.csv").is_file()
        else:
            assert not list(target.iterdir())

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    result = export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-03T12:00Z"), target, status=status
    )
    assert result.observations == 15
    assert [e.phase for e in events] == ["exporting"] * 4 + ["finalizing", "complete"]
    assert [e.completed_batches for e in events] == [0, 1, 2, 3, 3, 3]
    assert all(e.total_batches == 3 for e in events)
    assert [e.estimated_observations for e in events] == [None, 25, 13, 15, 15, 15]
    assert "continuing" in events[1].message()
    assert "40.0% of date range" in events[1].message()
    assert "~25 estimated total" in events[1].message()
    assert "still running" in events[-2].message()
    assert "Export complete" in events[-1].message()
    assert "exact total" in events[-1].message()


def test_progress_retry_pieces_do_not_finish_a_daily_batch_early(tmp_path, monkeypatch):
    from influxdb_client.rest import ApiException
    from datetime import timedelta

    events = []
    legacy = []

    def load(selection):
        left = export.parse_aware_rfc3339_utc(selection.start)
        right = export.parse_aware_rfc3339_utc(selection.stop)
        if right - left > timedelta(hours=6):
            raise ApiException(status=504)
        return pd.DataFrame([dict(timestamp=left, value=1)]).reindex(columns=export.COLUMNS)

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    result = export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "split",
        progress=lambda n, rows: legacy.append((n, rows)),
        status=events.append,
    )
    assert result.observations == 4
    exporting = [e for e in events if e.phase == "exporting"]
    assert [e.completed_batches for e in exporting] == [0, 0, 0, 0, 1]
    assert [e.covered_seconds / 3600 for e in exporting] == [0, 6, 12, 18, 24]
    assert all(e.total_batches == 1 for e in events)
    assert legacy == [(1, 1), (2, 2), (3, 3), (4, 4)]


def test_cancelled_export_reports_failure_without_published_files(tmp_path, monkeypatch):
    events = []

    def load(selection):
        left = export.parse_aware_rfc3339_utc(selection.start)
        if left.day == 2:
            raise KeyboardInterrupt()
        return pd.DataFrame([dict(timestamp=left, value=1)]).reindex(columns=export.COLUMNS)

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    with pytest.raises(KeyboardInterrupt):
        export.export_sensor_selection(
            export.ExportFilters("2026-01-01T00:00Z", "2026-01-03T00:00Z"),
            tmp_path / "cancelled",
            status=events.append,
        )
    assert events[-1].phase == "failed"
    assert events[-1].completed_batches == 1
    assert "cancelled or failed" in events[-1].message()
    assert not list(tmp_path.iterdir())


def test_empty_interval_does_not_predict_no_future_records(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(
        export, "_load_sensor_interval", lambda _: pd.DataFrame(columns=export.COLUMNS)
    )
    export.export_sensor_selection(
        export.ExportFilters("2026-01-01T00:00Z", "2026-01-02T00:00Z"),
        tmp_path / "empty-status",
        status=events.append,
    )
    assert events[1].estimated_observations is None
    assert "not yet estimated" in events[1].message()
    assert events[-1].estimated_observations == 0
