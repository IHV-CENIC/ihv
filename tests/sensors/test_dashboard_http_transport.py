"""Regression coverage for the shared dashboard HTTP transport."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from sensors.transport import http_transport
from sensors.purpleair import source as purpleair_source
from sensors.thingsboard import weather_gov_observations, weather_gov_station


class _Response(BytesIO):
    """Provide the context-manager protocol expected from ``urlopen`` responses."""

    def __init__(self, body: bytes, status: int = 200) -> None:
        """Retain response bytes and the status exposed by urllib responses."""

        super().__init__(body)
        self.status = status

    def __enter__(self) -> _Response:
        """Return this in-memory response for a ``with`` statement."""

        return self

    def __exit__(self, *_args: object) -> None:
        """Close the in-memory response after request decoding."""

        self.close()


def test_json_get_preserves_source_request_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pass source-owned URL, headers, method, and timeout to one shared GET.

    Args:
        monkeypatch: Pytest fixture used to replace the network boundary.
    """

    calls: list[tuple[Request, int]] = []

    def open_request(request: Request, *, timeout: int) -> _Response:
        calls.append((request, timeout))
        return _Response(b'{"station": "KSTS"}')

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
        lambda *_args, **_kwargs: _Response(b""),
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
        lambda *_args, **_kwargs: _Response(b"\xef\xbb\xbfSTATION,DATE\nKSTS,2026-01-01\n"),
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

    def open_request(request: Request, *, timeout: int) -> _Response:
        calls.append((request, timeout))
        return _Response(b"accepted", 202)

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

    def reject(request: Request, *, timeout: int) -> _Response:
        del timeout
        raise HTTPError(request.full_url, 422, "unprocessable", {}, BytesIO(b"bad row"))

    monkeypatch.setattr(http_transport, "urlopen", reject)

    assert http_transport.post_bytes(
        "https://sink.example.test/events",
        payload=b"invalid",
        headers={},
        timeout_seconds=30,
    ) == http_transport.HttpResponse(422, b"bad row")


def test_source_domains_do_not_expose_transport_compatibility_surfaces() -> None:
    """Keep request mechanics public only from their direct transport owner."""

    assert http_transport.__all__ == [
        "HttpResponse",
        "get_json",
        "get_text",
        "open_http_response",
        "post_bytes",
    ]
    assert "get_json" not in purpleair_source.__dict__
    assert "get_api_json" not in purpleair_source.__dict__
    assert "_api_json" not in purpleair_source.__dict__
    assert "JsonFetcher" not in purpleair_source.__dict__
    assert "ApiJsonFetcher" not in purpleair_source.__dict__
    assert "get_json" not in weather_gov_observations.__dict__
    assert "JsonFetcher" not in weather_gov_observations.__dict__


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

    def open_request(request: Request, *, timeout: int) -> _Response:
        calls.append((request, timeout))
        return _Response(json.dumps(next(bodies)).encode())

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    station = weather_gov_station.resolve_nearest_station()
    moment = datetime(2026, 9, 8, tzinfo=timezone.utc)
    assert (
        weather_gov_observations.fetch_station_observations(
            station.station_id, start=moment, end=moment
        )
        == []
    )
    assert [request.full_url for request, _ in calls] == [
        "https://api.weather.gov/points/38.4553,-122.8992",
        "https://api.weather.gov/stations",
        weather_gov_observations.station_observations_url("KSTS", start=moment, end=moment),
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
    calls = []

    def open_request(request, *, timeout):
        calls.append(timeout)
        return _Response(b'{"stored":true}')

    monkeypatch.setattr(http_transport, "urlopen", open_request)
    assert http_transport.get_json(
        "https://environment.example.test/storage", headers={}, timeout_seconds=timeout
    ) == {"stored": True}
    assert calls == [timeout]


@pytest.mark.parametrize("timeout", [0, -0.001, -1])
def test_get_rejects_nonpositive_timeout_before_transport(monkeypatch, timeout):
    def unexpected_request(*args, **kwargs):
        raise AssertionError("Invalid timeout reached transport")

    monkeypatch.setattr(http_transport, "urlopen", unexpected_request)
    with pytest.raises(ValueError, match="timeout_seconds must be positive"):
        http_transport.get_json(
            "https://environment.example.test/storage", headers={}, timeout_seconds=timeout
        )
