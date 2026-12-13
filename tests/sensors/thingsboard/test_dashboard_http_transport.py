"""Regression coverage for the shared dashboard HTTP transport."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
import ssl
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from sensors.transport import http_transport
from sensors.purpleair import source as purpleair_source
from sensors.thingsboard.weather_gov import observations, station as weather_gov_station

from tests.support.http_response_support import FakeHTTPResponse


def test_json_get_preserves_source_request_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pass source-owned URL, headers, method, and timeout to one shared GET.

    Args:
        monkeypatch: Pytest fixture used to replace the network boundary.
    """

    calls: list[tuple[Request, int]] = []

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        calls.append((request, timeout))
        return FakeHTTPResponse(b'{"station": "KSTS"}')

    monkeypatch.setattr(http_transport, "urlopen", open_request)

    payload = http_transport.get_json(
        "https://environment.example.test/observations",
        headers={"Accept": "application/json", "User-Agent": "IHV test"},
        timeout_seconds=30,
    )

    assert payload == {"station": "KSTS"}
    request, timeout = calls[0]
    assert request.full_url == "https://environment.example.test/observations"
    assert request.get_method() == "GET"
    assert request.get_header("Accept") == "application/json"
    assert request.get_header("User-agent") == "IHV test"
    assert timeout == 30


def test_json_get_distinguishes_allowed_and_required_empty_bodies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Map an explicitly allowed empty response to ``None`` and reject it otherwise.

    Args:
        monkeypatch: Pytest fixture used to replace the network boundary.
    """

    monkeypatch.setattr(
        http_transport,
        "urlopen",
        lambda *_args, **_kwargs: FakeHTTPResponse(b""),
    )

    assert (
        http_transport.get_json(
            "https://environment.example.test/empty",
            headers={},
            timeout_seconds=5,
            allow_empty=True,
        )
        is None
    )
    with pytest.raises(json.JSONDecodeError):
        http_transport.get_json(
            "https://environment.example.test/empty",
            headers={},
            timeout_seconds=5,
        )


def test_text_get_supports_noaa_utf8_bom_decoding(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retain NOAA CSV decoding that removes an optional UTF-8 byte-order mark.

    Args:
        monkeypatch: Pytest fixture used to replace the network boundary.
    """

    monkeypatch.setattr(
        http_transport,
        "urlopen",
        lambda *_args, **_kwargs: FakeHTTPResponse(
            b"\xef\xbb\xbfSTATION,DATE\nKSTS,2026-01-01\n"
        ),
    )

    assert http_transport.get_text(
        "https://environment.example.test/archive.csv",
        headers={"User-Agent": "IHV test"},
        timeout_seconds=60,
        encoding="utf-8-sig",
    ).startswith("STATION,DATE")


def test_post_preserves_request_and_success_response_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send exact caller bytes and consume the complete successful response."""

    calls: list[tuple[Request, int]] = []

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        calls.append((request, timeout))
        return FakeHTTPResponse(b"accepted", 202)

    monkeypatch.setattr(http_transport, "urlopen", open_request)

    response = http_transport.post_bytes(
        "https://sink.example.test/events",
        payload=b'{"value":1}',
        headers={"Authorization": "Bearer token", "Content-Type": "application/json"},
        timeout_seconds=20,
    )

    request, timeout = calls[0]
    assert request.full_url == "https://sink.example.test/events"
    assert request.get_method() == "POST"
    assert request.data == b'{"value":1}'
    assert request.get_header("Authorization") == "Bearer token"
    assert request.get_header("Content-type") == "application/json"
    assert timeout == 20
    assert response == http_transport.HttpResponse(202, b"accepted")


def test_post_preserves_http_error_status_and_body(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return rejected-response evidence for caller-owned status policy."""

    def reject(request: Request, *, timeout: int) -> FakeHTTPResponse:
        del timeout
        raise HTTPError(request.full_url, 422, "unprocessable", {}, BytesIO(b"bad row"))

    monkeypatch.setattr(http_transport, "urlopen", reject)

    assert http_transport.post_bytes(
        "https://sink.example.test/events",
        payload=b"invalid",
        headers={},
        timeout_seconds=30,
    ) == http_transport.HttpResponse(422, b"bad row")


def test_request_json_encodes_the_body_and_passes_the_tls_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send JSON with the client TLS context, keep a caller Accept, and map empty to None."""

    calls: list[tuple[Request, dict[str, object]]] = []
    bodies = iter([b'{"id": "created"}', b""])

    def open_request(request: Request, **options: object) -> FakeHTTPResponse:
        calls.append((request, options))
        return FakeHTTPResponse(next(bodies))

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    tls = ssl.create_default_context()

    created = http_transport.request_json(
        "https://api.example.test/items",
        method="POST",
        headers={"Authorization": "Bearer fake"},
        payload={"name": "probe"},
        ssl_context=tls,
    )
    empty = http_transport.request_json(
        "https://api.example.test/items/1",
        method="DELETE",
        headers={"Accept": "*/*"},
        timeout_seconds=5,
    )

    assert (created, empty) == ({"id": "created"}, None)
    post, post_options = calls[0]
    assert post.get_method() == "POST"
    assert post.get_header("Accept") == "application/json"
    assert post.get_header("Content-type") == "application/json"
    assert post.get_header("Authorization") == "Bearer fake"
    assert json.loads(post.data or b"") == {"name": "probe"}
    assert post_options == {"context": tls}
    delete, delete_options = calls[1]
    assert delete.get_method() == "DELETE"
    assert delete.data is None
    assert delete.get_header("Accept") == "*/*"
    assert delete_options == {"timeout": 5}


def test_source_domains_do_not_expose_transport_compatibility_surfaces() -> None:
    """Keep request mechanics public only from their direct transport owner."""

    assert http_transport.__all__ == [
        "HttpResponse",
        "get_json",
        "get_text",
        "open_http_response",
        "post_bytes",
        "request_json",
    ]
    assert "get_json" not in purpleair_source.__dict__
    assert "get_api_json" not in purpleair_source.__dict__
    assert "_api_json" not in purpleair_source.__dict__
    assert "JsonFetcher" not in purpleair_source.__dict__
    assert "ApiJsonFetcher" not in purpleair_source.__dict__
    assert "get_json" not in observations.__dict__
    assert "JsonFetcher" not in observations.__dict__


def test_weather_gov_discovery_and_pages_share_request_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise default source requests through the shared transport without network access."""

    calls: list[tuple[Request, int]] = []
    bodies = iter(
        [
            {"properties": {"observationStations": "https://api.weather.gov/stations"}},
            {
                "features": [
                    {
                        "geometry": {"coordinates": [-122.8, 38.5]},
                        "properties": {"stationIdentifier": "KSTS", "name": "Station"},
                    }
                ]
            },
            {"features": [], "pagination": {"next": "https://api.weather.gov/next"}},
            {"features": []},
        ]
    )

    def open_request(request: Request, *, timeout: int) -> FakeHTTPResponse:
        calls.append((request, timeout))
        return FakeHTTPResponse.from_json(next(bodies))

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    station = weather_gov_station.resolve_nearest_station()
    moment = datetime(2026, 9, 8, tzinfo=timezone.utc)
    assert (
        observations.fetch_station_observations(station.station_id, start=moment, end=moment)
        == []
    )
    assert [request.full_url for request, _ in calls] == [
        "https://api.weather.gov/points/38.4553,-122.8992",
        "https://api.weather.gov/stations",
        observations.station_observations_url("KSTS", start=moment, end=moment),
        "https://api.weather.gov/next",
    ]
    for request, timeout in calls:
        assert request.get_method() == "GET"
        assert request.get_header("Accept") == "application/geo+json, application/json"
        assert request.get_header("User-agent") == (
            "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"
        )
        assert timeout == 30


@pytest.mark.parametrize("timeout", [0.001, 0.5, 0.999, 1])
def test_get_passes_positive_fractional_timeout_unchanged(monkeypatch, timeout):
    """Pass any positive timeout, fractional or whole, to the transport unchanged."""
    calls = []

    def open_request(request, *, timeout):
        calls.append(timeout)
        return FakeHTTPResponse(b'{"stored":true}')

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    assert http_transport.get_json(
        "https://environment.example.test/storage", headers={}, timeout_seconds=timeout
    ) == {"stored": True}
    assert calls == [timeout]


@pytest.mark.parametrize("timeout", [0, -0.001, -1])
def test_get_rejects_nonpositive_timeout_before_transport(monkeypatch, timeout):
    """Reject a zero or negative timeout before any request reaches the transport."""

    def unexpected_request(*args, **kwargs):
        raise AssertionError("Invalid timeout reached transport")

    monkeypatch.setattr(http_transport, "urlopen", unexpected_request)
    with pytest.raises(ValueError, match="timeout_seconds must be positive"):
        http_transport.get_json(
            "https://environment.example.test/storage", headers={}, timeout_seconds=timeout
        )
