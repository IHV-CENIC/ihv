"""Regression coverage for shared environmental-source HTTP GET transport."""

from __future__ import annotations

from io import BytesIO
import json
from urllib.request import Request

import pytest

from dashboard import environmental_source_http
from dashboard.purpleair import source as purpleair_source
from dashboard.thingsboard import weather_gov_observations


class _Response(BytesIO):
    """Provide the context-manager protocol expected from ``urlopen`` responses."""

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

    monkeypatch.setattr(environmental_source_http, "urlopen", open_request)

    payload = environmental_source_http.get_json(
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
        environmental_source_http,
        "urlopen",
        lambda *_args, **_kwargs: _Response(b""),
    )

    assert (
        environmental_source_http.get_json(
            "https://environment.example.test/empty",
            headers={},
            timeout_seconds=5,
            allow_empty=True,
        )
        is None
    )
    with pytest.raises(json.JSONDecodeError):
        environmental_source_http.get_json(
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
        environmental_source_http,
        "urlopen",
        lambda *_args, **_kwargs: _Response(b"\xef\xbb\xbfSTATION,DATE\nKSTS,2026-01-01\n"),
    )

    assert environmental_source_http.get_text(
        "https://environment.example.test/archive.csv",
        headers={"User-Agent": "IHV test"},
        timeout_seconds=60,
        encoding="utf-8-sig",
    ).startswith("STATION,DATE")


def test_source_domains_do_not_expose_transport_compatibility_surfaces() -> None:
    """Keep request mechanics public only from their direct transport owner."""

    assert environmental_source_http.__all__ == ["get_json", "get_text"]
    assert "get_json" not in purpleair_source.__dict__
    assert "get_api_json" not in purpleair_source.__dict__
    assert "_api_json" not in purpleair_source.__dict__
    assert "JsonFetcher" not in purpleair_source.__dict__
    assert "ApiJsonFetcher" not in purpleair_source.__dict__
    assert "get_json" not in weather_gov_observations.__dict__
    assert "JsonFetcher" not in weather_gov_observations.__dict__
