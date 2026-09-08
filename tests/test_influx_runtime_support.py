"""Contracts for the support module shared by the InfluxDB runtime programs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib
import io
import json
import sys
import urllib.error
import urllib.request

import pytest

from dashboard.influxdb.runtime import runtime_support


class _Response:
    """Stand in for the context-managed response returned by ``urlopen``."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[urllib.request.Request, int]]:
    """Capture each request with its timeout and answer with one encoded JSON object."""

    captured: list[tuple[urllib.request.Request, int]] = []

    def urlopen(request: urllib.request.Request, timeout: int = 0) -> _Response:
        captured.append((request, timeout))
        return _Response(b'{"orgs": []}')

    monkeypatch.setattr(runtime_support.urllib.request, "urlopen", urlopen)
    return captured


def test_log_stamps_every_line_in_utc_and_flushes(capsys, monkeypatch) -> None:
    """Container log collection needs a stamped, flushed line from every program."""

    flushed: list[bool] = []
    builtin_print = print

    def record(*args: object, **kwargs: object) -> None:
        flushed.append(bool(kwargs.get("flush")))
        builtin_print(*args, **{k: v for k, v in kwargs.items() if k != "flush"})

    monkeypatch.setattr("builtins.print", record)
    runtime_support.log("standby reachable")
    line = capsys.readouterr().out.strip()
    stamp, message = line.split(" ", 1)
    assert message == "standby reachable"
    assert datetime.fromisoformat(stamp).tzinfo == timezone.utc
    assert stamp.endswith("+00:00") and "." not in stamp
    assert flushed == [True]


@pytest.mark.parametrize(
    "value,expected",
    [
        (datetime(2026, 9, 7, 17, 15, 30, tzinfo=timezone.utc), "2026-09-07T17:15:30Z"),
        (
            datetime(2026, 9, 7, 10, 15, 30, 123456, tzinfo=timezone(timedelta(hours=-7))),
            "2026-09-07T17:15:30Z",
        ),
    ],
)
def test_utc_second_stamp_converts_and_truncates(value: datetime, expected: str) -> None:
    """Offsets convert to UTC and sub-second precision never reaches the stamp."""

    assert runtime_support.utc_second_stamp(value) == expected


def test_api_sends_the_token_and_decodes_the_response(sent) -> None:
    """An authenticated read carries the token and no request body."""

    assert runtime_support.api("http://influx", "/api/v2/orgs", "secret") == {"orgs": []}
    ((request, timeout),) = sent
    assert request.full_url == "http://influx/api/v2/orgs"
    assert request.get_method() == "GET"
    assert request.data is None
    assert request.headers["Authorization"] == "Token secret"
    assert "Content-type" not in request.headers
    assert timeout == runtime_support.API_TIMEOUT_S


def test_api_omits_authorization_for_an_unauthenticated_endpoint(sent) -> None:
    """The health endpoint is reachable without a token, so none is sent."""

    runtime_support.api("http://influx", "/health", None)
    assert "Authorization" not in sent[0][0].headers


def test_api_posts_a_json_body_with_its_content_type(sent) -> None:
    """A write encodes its body as JSON and declares the type only when there is one."""

    runtime_support.api(
        "http://influx", "/api/v2/buckets", "secret", method="POST", body={"name": "ihv"}
    )
    ((request, _),) = sent
    assert request.get_method() == "POST"
    assert json.loads(request.data) == {"name": "ihv"}
    assert request.headers["Content-type"] == "application/json"


def test_api_returns_an_empty_mapping_for_an_empty_body(monkeypatch) -> None:
    """A 204-style empty response decodes to an empty mapping, not a decode error."""

    monkeypatch.setattr(
        runtime_support.urllib.request, "urlopen", lambda *a, **k: _Response(b"")
    )
    assert runtime_support.api("http://influx", "/api/v2/replications", "secret") == {}


def test_api_reports_the_status_and_body_of_an_http_error(monkeypatch) -> None:
    """An InfluxDB error explains itself only in its body, so keep that detail."""

    def urlopen(*args: object, **kwargs: object) -> _Response:
        raise urllib.error.HTTPError(
            "http://influx/api/v2/buckets",
            422,
            "Unprocessable Entity",
            {},  # type: ignore[arg-type]
            io.BytesIO(b'{"message":"bucket name is not unique"}'),
        )

    monkeypatch.setattr(runtime_support.urllib.request, "urlopen", urlopen)
    with pytest.raises(RuntimeError) as failure:
        runtime_support.api(
            "http://influx", "/api/v2/buckets", "secret", method="POST", body={}
        )
    message = str(failure.value)
    assert "POST http://influx/api/v2/buckets" in message
    assert "422" in message
    assert "bucket name is not unique" in message
    assert failure.value.__cause__ is None


def test_api_closes_the_error_response_before_raising(monkeypatch) -> None:
    """HTTPError is itself the response stream, and an unclosed one leaks.

    Its file object then raises ResourceWarning at garbage collection, inside
    whatever unrelated test happens to be running under ``pytest -W error``.
    """

    stream = io.BytesIO(b'{"message":"bucket name is not unique"}')

    def urlopen(*args: object, **kwargs: object) -> _Response:
        raise urllib.error.HTTPError(
            "http://influx/api/v2/buckets",
            409,
            "Conflict",
            {},  # type: ignore[arg-type]
            stream,
        )

    monkeypatch.setattr(runtime_support.urllib.request, "urlopen", urlopen)
    with pytest.raises(RuntimeError):
        runtime_support.api("http://influx", "/api/v2/buckets", "secret")
    assert stream.closed


def test_module_imports_without_any_influxdb_token(monkeypatch) -> None:
    """The bridge Deployment must import this module without ``INFLUX_TOKEN``.

    Its manifest supplies ``INFLUXDB_TOKEN`` only, so a module-level lookup of the
    CronJob variable here would stop the long-running bridge from starting.
    """

    monkeypatch.delenv("INFLUX_TOKEN", raising=False)
    monkeypatch.delenv("INFLUXDB_TOKEN", raising=False)
    monkeypatch.delitem(sys.modules, runtime_support.__name__, raising=False)
    reloaded = importlib.import_module(runtime_support.__name__)
    assert reloaded.API_TIMEOUT_S == 60
