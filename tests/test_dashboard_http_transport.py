"""Regression coverage for the shared dashboard HTTP transport."""

from __future__ import annotations

from io import BytesIO
import json
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from dashboard import http_transport
from dashboard.purpleair import source as purpleair_source
from dashboard.thingsboard import weather_gov_observations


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
