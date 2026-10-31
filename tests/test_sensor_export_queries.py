"""Protect authenticated sensor queries, native records, and interval retries."""

import csv
import io
import json
import pandas as pd
from unittest.mock import MagicMock

import pytest

from sensors.influxdb import sensor_export as export, sensor_export_records as export_records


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
    monkeypatch.setenv("INFLUXDB_TOKEN", "fixture-personal-reader")
    """Preserve native values, tag identities, and nanosecond timestamps in public reads."""
    catalog = pd.DataFrame([{"device_name": "one", "sensor_type": "soil", "block": "Cc"}])
    for column in export_records.METADATA_COLUMNS:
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
    """Reject error tables, incomplete rows, and missing native annotations."""
    with pytest.raises(ValueError, match="error table"):
        list(
            export_records.native_records(
                iter([["", "error", "reference"], ["", "bad query", "x"]])
            )
        )
    lines = list(native_csv([("double", "1", "soil", "2026-03-15T00:00:00Z")]))
    lines[-1].pop()
    with pytest.raises(ValueError, match="incomplete record"):
        list(export_records.native_records(iter(lines)))
    with pytest.raises(ValueError, match="annotations"):
        list(export_records.native_records(iter(lines[3:])))


def test_native_csv_handles_quoted_tags_and_raw_strings():
    """Preserve quoted tag fields and raw multiline values from annotated CSV."""
    lines = list(
        native_csv([("string", "0.0 14.0\n=raw", 'soil,"two"', "2026-03-15T00:00:00Z")])
    )
    stream = io.StringIO()
    csv.writer(stream).writerows(lines)
    result = list(export_records.native_records(csv.reader(io.StringIO(stream.getvalue()))))
    assert result[0]["value"] == "0.0 14.0\n=raw"
    assert json.loads(result[0]["source_tags_json"])["application_name"] == 'soil,"two"'


def test_authenticated_export_combines_filters_with_personal_credentials(monkeypatch):
    """Combine catalog filters and use the explicitly supplied personal read token."""
    catalog = pd.DataFrame(
        [
            {"device_name": "one", "sensor_type": "soil", "block": "P"},
            {"device_name": "two", "sensor_type": "soil", "block": "Cc"},
            {"device_name": "three", "sensor_type": "air", "block": "P"},
        ]
    )
    for column in export_records.METADATA_COLUMNS:
        catalog[column] = None
    catalog.loc[0, "slope"] = "upslope"
    catalog.loc[0, "latitude"] = 38.461576282
    monkeypatch.setattr(export, "sensor_catalog", lambda: catalog)
    monkeypatch.setenv("INFLUXDB_TOKEN", "fixture-personal-reader")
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
    assert factory.call_args.kwargs["token"] == "fixture-personal-reader"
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
    """Reject invalid time bounds before creating a query client."""
    factory = MagicMock(side_effect=AssertionError("network used"))
    monkeypatch.setattr(export, "InfluxDBClient", factory)
    with pytest.raises(ValueError):
        export.load_sensor_export(export.ExportFilters(start, stop))


def test_unknown_filter_does_not_export_the_whole_fleet():
    """Reject unmatched fleet filters before querying observations."""
    with pytest.raises(ValueError, match="No fleet devices"):
        export.load_sensor_export(
            export.ExportFilters(
                "2026-09-08T00:00:00Z", "2026-09-09T00:00:00Z", blocks=("unknown",)
            )
        )


def test_catalog_uses_current_blocks_and_groups_soil_devices():
    """Exclude EM300-DI and retain current block, sensor group, and location metadata."""
    catalog = export.sensor_catalog().set_index("device_name")
    assert "EM300-DI" not in catalog.index
    assert catalog.loc["EM500-CO2-915M-1", "block"] == "P"
    assert catalog.loc["SE01-LS-1", "sensor_type"] == "SE01-LS"
    entry = json.loads(export.CATALOG_PATH.read_text())["by_device_name"]["EM500-CO2-915M-1"]
    for column in export_records.METADATA_COLUMNS:
        assert catalog.loc["EM500-CO2-915M-1", column] == entry[column]


def test_metadata_filters_select_exact_device_with_inclusive_ranges(monkeypatch):
    """Apply all metadata bounds inclusively to select the exact catalog device."""
    monkeypatch.setenv("INFLUXDB_TOKEN", "fixture-personal-reader")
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
    """Reject reversed, non-finite, and incomplete bounds before querying."""
    monkeypatch.setattr(export, "InfluxDBClient", MagicMock(side_effect=AssertionError))
    with pytest.raises(ValueError, match="range"):
        export.load_sensor_export(
            export.ExportFilters(
                "2026-09-08T00:00:00Z",
                "2026-09-09T00:00:00Z",
                latitude_range=bounds,
            )
        )


def test_timeout_subdivision_has_no_duplicates(monkeypatch):
    """Split timed-out days into contiguous intervals without duplicate timestamps."""
    from influxdb_client.rest import ApiException
    from datetime import timedelta

    successful = []

    def load(filters):
        left = export.parse_aware_rfc3339_utc(filters.start)
        right = export.parse_aware_rfc3339_utc(filters.stop)
        if right - left > timedelta(hours=6):
            raise ApiException(status=504)
        successful.append((left, right))
        return pd.DataFrame([dict(timestamp=left, value=1)]).reindex(
            columns=export_records.COLUMNS
        )

    monkeypatch.setattr(export, "_load_sensor_interval", load)
    result = export.load_sensor_export(
        export.ExportFilters("2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z")
    )
    assert len(result) == 4
    assert result.timestamp.is_unique
    assert all(a[1] == b[0] for a, b in zip(successful, successful[1:]))


@pytest.mark.parametrize("status,expected_calls", [(401, 1), (504, 1)])
def test_short_failed_request_stops(monkeypatch, status, expected_calls):
    """Stop unauthorized requests and failures that already reach the minimum interval."""
    from influxdb_client.rest import ApiException

    loader = MagicMock(side_effect=ApiException(status=status))
    monkeypatch.setattr(export, "_load_sensor_interval", loader)
    with pytest.raises(ApiException):
        export.load_sensor_export(
            export.ExportFilters("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")
        )
    assert loader.call_count == expected_calls


def test_raw_export_requires_personal_credentials(monkeypatch):
    """Retired shared public credentials must never authorize a raw export."""
    monkeypatch.delenv("INFLUXDB_TOKEN", raising=False)
    monkeypatch.setattr(
        export, "InfluxDBClient", MagicMock(side_effect=AssertionError("raw client used"))
    )
    with pytest.raises(RuntimeError, match="personal"):
        export.load_sensor_export(
            export.ExportFilters("2026-10-30T00:00:00Z", "2026-10-31T00:00:00Z")
        )
