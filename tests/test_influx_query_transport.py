"""Tests for the shared authenticated InfluxDB CSV-query transport."""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from dashboard import http_transport
from dashboard.influxdb import query_transport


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

    repository = Path(__file__).resolve().parents[1]
    for relative_path in (
        "dashboard/influxdb/fleet_backfill_influx.py",
        "dashboard/influxdb/replay_primary_device_window.py",
        "dashboard/purpleair/verify_historical.py",
    ):
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "from dashboard.influxdb.query_transport import" in source
        assert "stream_flux_csv_rows" in source
        assert "urlopen" not in source
        assert "csv.DictReader" not in source
        assert '"dialect"' not in source

    query_source = Path(query_transport.__file__).read_text(encoding="utf-8")
    assert "from dashboard.http_transport import open_http_response" in query_source
    assert "urlopen" not in query_source
    assert "Request(" not in query_source
