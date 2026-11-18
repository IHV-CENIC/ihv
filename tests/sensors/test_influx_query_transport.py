"""Tests for the shared authenticated InfluxDB CSV-query transport."""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from sensors.transport import http_transport
from sensors.influxdb import query_transport


class _Response(BytesIO):
    """Provide the context-manager stream returned by ``urlopen``."""

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_stream_flux_csv_rows_owns_request_shape_and_streaming(monkeypatch) -> None:
    """Send the canonical JSON dialect and yield projected CSV rows in response order."""

    observed: dict[str, object] = {}

    def open_request(request: Request, *, timeout: int) -> _Response:
        observed.update(request=request, timeout=timeout)
        return _Response(b"device_name,event_ns\nSE01-LS-1,1000\nSE01-LS-2,2000\n")

    monkeypatch.setattr(http_transport, "urlopen", open_request)

    rows = list(
        query_transport.stream_flux_csv_rows(
            "https://influx.example/",
            "secret-token",
            "Iron Horse Vineyards",
            'from(bucket: "ihv")',
            timeout=180,
        )
    )

    request = observed["request"]
    assert isinstance(request, Request)
    assert request.full_url == ("https://influx.example/api/v2/query?org=Iron+Horse+Vineyards")
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Token secret-token"
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("Accept") == "text/csv"
    assert json.loads(request.data or b"") == {
        "query": 'from(bucket: "ihv")',
        "type": "flux",
        "dialect": {"annotations": [], "header": True, "delimiter": ","},
    }
    assert observed["timeout"] == 180
    assert rows == [
        {"device_name": "SE01-LS-1", "event_ns": "1000"},
        {"device_name": "SE01-LS-2", "event_ns": "2000"},
    ]


@pytest.mark.parametrize(
    ("body", "expected"),
    (
        (
            b",result,table,_time,_field,_value\n"
            b",,0,2026-10-05T15:23:39Z,temperatureF,72.0\n\n"
            b",result,table,_time,_field,_value\n"
            b",,1,2026-10-05T15:23:39Z,sensorName,Iron Horse Vineyards\n",
            [
                {
                    "": "",
                    "result": "",
                    "table": "0",
                    "_time": "2026-10-05T15:23:39Z",
                    "_field": "temperatureF",
                    "_value": "72.0",
                },
                {
                    "": "",
                    "result": "",
                    "table": "1",
                    "_time": "2026-10-05T15:23:39Z",
                    "_field": "sensorName",
                    "_value": "Iron Horse Vineyards",
                },
            ],
        ),
        (
            b"_time,_value\n2026-10-05T15:23:39Z,72.0\n\n"
            b"_value,_time,device_name\n"
            b'"line one\n\nline two",2026-10-05T15:23:39Z,PurpleAir-IHV\n',
            [
                {"_time": "2026-10-05T15:23:39Z", "_value": "72.0"},
                {
                    "_value": "line one\n\nline two",
                    "_time": "2026-10-05T15:23:39Z",
                    "device_name": "PurpleAir-IHV",
                },
            ],
        ),
        (
            b"device_name,event_ns\ndevice_name,event_ns\n",
            [{"device_name": "device_name", "event_ns": "event_ns"}],
        ),
    ),
    ids=("repeated-header", "changed-schema-and-quoted-newlines", "header-like-data"),
)
def test_stream_flux_csv_rows_handles_table_boundaries(
    monkeypatch: pytest.MonkeyPatch,
    body: bytes,
    expected: list[dict[str, str]],
) -> None:
    """Use each table's header without dropping valid data that resembles a header."""

    def open_request(_request: Request, *, timeout: int) -> _Response:
        del timeout
        return _Response(body)

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    assert (
        list(
            query_transport.stream_flux_csv_rows(
                "https://influx.example", "secret-token", "ihv", "query", timeout=15
            )
        )
        == expected
    )


def test_stream_flux_csv_rows_rejects_malformed_table_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a partial row instead of passing missing cells as telemetry values."""

    def open_request(_request: Request, *, timeout: int) -> _Response:
        del timeout
        return _Response(b"_time,_value\n2026-10-05T15:23:39Z\n")

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    with pytest.raises(ValueError, match="column count"):
        list(
            query_transport.stream_flux_csv_rows(
                "https://influx.example", "secret-token", "ihv", "query", timeout=15
            )
        )


@pytest.mark.parametrize(
    "error",
    (
        HTTPError("https://influx.example", 422, "rejected", {}, BytesIO(b"bad query")),
        URLError("offline"),
    ),
)
def test_stream_flux_csv_rows_propagates_transport_errors(
    monkeypatch: pytest.MonkeyPatch,
    error: HTTPError | URLError,
) -> None:
    """Retain caller-visible HTTP and network failures from the shared executor."""

    def reject(_request: Request, *, timeout: int) -> _Response:
        del timeout
        raise error

    monkeypatch.setattr(http_transport, "urlopen", reject)

    with pytest.raises(type(error)):
        list(
            query_transport.stream_flux_csv_rows(
                "https://influx.example",
                "secret-token",
                "Iron Horse Vineyards",
                'from(bucket: "ihv")',
                timeout=180,
            )
        )


def test_flux_query_consumers_use_the_direct_transport_owner() -> None:
    """Keep request execution and CSV parsing in their direct shared owners."""

    repository = Path(__file__).resolve().parents[2]
    for relative_path in (
        "sensors/influxdb/fleet_backfill_influx.py",
        "sensors/influxdb/replay_primary_device_window.py",
        "sensors/purpleair/verify_historical.py",
    ):
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "from sensors.influxdb.query_transport import" in source
        assert "stream_flux_csv_rows" in source
        assert "urlopen" not in source
        assert "csv.DictReader" not in source
        assert '"dialect"' not in source

    query_source = Path(query_transport.__file__).read_text(encoding="utf-8")
    assert "from sensors.transport.http_transport import open_http_response" in query_source
    assert "urlopen" not in query_source
    assert "Request(" not in query_source
