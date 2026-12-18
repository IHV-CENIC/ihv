"""Check the one reader of the anonymous sensor API: its retry policy and its page checks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from sensors.influxdb import public_pages
from sensors.influxdb.public_readings import PublicReadingsContract
from sensors.transport import http_transport
from tests.support.http_response_support import FakeHTTPResponse

URL = "https://api.invalid/anonymous/v1/measurements"
START = datetime(2026, 10, 30, tzinfo=timezone.utc)
STOP = START + timedelta(days=1)


def _status(code: int, retry_after: str | None = None) -> HTTPError:
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError(URL, code, "status", headers, BytesIO(b""))


class _DroppedRead(FakeHTTPResponse):
    def read(self, size=-1):
        raise ConnectionResetError("connection dropped during the read")


@pytest.fixture
def replies(monkeypatch):
    """Answer each request with the next reply, and record each wait."""
    queue: list[object] = []
    waits: list[int] = []

    def urlopen(request, timeout):
        reply = queue.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    monkeypatch.setattr(public_pages.time, "sleep", waits.append)
    return queue, waits


def test_a_transient_status_waits_at_least_its_retry_after(replies):
    """Retry a 503 after the longer of the backoff and the Retry-After seconds."""
    queue, waits = replies
    queue += [_status(503, "30"), _status(429), FakeHTTPResponse.from_json({"a": 1})]
    assert public_pages.request_json(URL) == {"a": 1}
    assert waits == [30, 10]


def test_a_dropped_connection_during_the_read_is_retried(replies):
    """Retry a network failure that happens after the response started."""
    queue, waits = replies
    queue += [_DroppedRead(b"{}"), FakeHTTPResponse.from_json({"a": 1})]
    assert public_pages.request_json(URL) == {"a": 1}
    assert waits == [5]


def test_a_client_error_fails_at_once(replies):
    """Raise a 404 at once, because a retry cannot change it."""
    queue, waits = replies
    queue.append(_status(404))
    with pytest.raises(HTTPError):
        public_pages.request_json(URL)
    assert waits == []


def test_the_last_transient_failure_is_raised(replies):
    """Stop after 4 attempts and raise the last failure."""
    queue, waits = replies
    queue += [_status(502)] * 4
    with pytest.raises(HTTPError):
        public_pages.request_json(URL)
    assert waits == [5, 10, 15]


def _page(params: dict[str, list[str]], **changes: object) -> FakeHTTPResponse:
    offset, limit = int(params["offset"][0]), int(params["limit"][0])
    page = {
        "source": "influxdb-standby",
        "start": params["start"][0],
        "stop": params["stop"][0],
        "measurement": params["measurement"][0],
        "limit": limit,
        "offset": offset,
        "next_offset": offset + limit if offset == 0 else None,
        "readings": [
            {
                "time": params["start"][0],
                "sensor": "sensor-" + "a" * 24,
                "measurement": params["measurement"][0],
                "value": 1.5,
            }
        ],
    }
    page.update(changes)
    return FakeHTTPResponse.from_json(page)


def _serve(monkeypatch, **changes: object) -> list[dict[str, list[str]]]:
    """Serve real-shaped pages with ``changes`` on each one, and record each query."""
    queries = []

    def urlopen(request, timeout):
        params = parse_qs(urlsplit(request.full_url).query)
        queries.append(params)
        return _page(params, **changes)

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    return queries


def _read(start: datetime = START, stop: datetime = STOP) -> list[dict]:
    return list(
        public_pages.window_readings(
            "temperature",
            start,
            stop,
            contract=PublicReadingsContract(),
            limit=2,
            base_url="https://api.invalid/anonymous/v1",
        )
    )


def test_a_window_reads_each_page_and_sends_utc_times(monkeypatch):
    """Send UTC times, which the API echoes, for a window given in another offset."""
    queries = _serve(monkeypatch)
    pacific = timezone(timedelta(hours=-8))
    rows = _read(START.astimezone(pacific), STOP.astimezone(pacific))
    assert len(rows) == 2
    assert [query["offset"] for query in queries] == [["0"], ["2"]]
    assert {query["start"][0] for query in queries} == {"2026-10-30T00:00:00+00:00"}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"source": "influxdb-primary"}, "selection differs"),
        ({"limit": 3}, "selection differs"),
        ({"next_offset": 1}, "pagination cursor"),
        ({"next_offset": 2_000_000}, "pagination cursor"),
        ({"readings": [{}] * 3}, "reading count"),
    ],
)
def test_a_page_that_breaks_the_api_contract_stops_the_read(monkeypatch, changes, message):
    """Reject a page from another source, a changed selection, a bad cursor, or extra rows."""
    _serve(monkeypatch, **changes)
    with pytest.raises(ValueError, match=message):
        _read()


def test_a_cursor_that_rereads_a_reading_stops_the_read(monkeypatch):
    """Reject a cursor of offset + 1, which advances but reads a reading twice."""

    def urlopen(request, timeout):
        params = parse_qs(urlsplit(request.full_url).query)
        offset = int(params["offset"][0])
        return _page(params, next_offset=offset + 1 if offset < 3 else None)

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    with pytest.raises(ValueError, match="pagination cursor"):
        _read()


def test_a_reading_outside_its_window_stops_the_read(monkeypatch):
    """Reject a reading at the exclusive stop of its window."""
    _serve(
        monkeypatch,
        readings=[
            {
                "time": STOP.isoformat(),
                "sensor": "sensor-" + "a" * 24,
                "measurement": "temperature",
                "value": 1.5,
            }
        ],
    )
    with pytest.raises(ValueError, match="outside its requested window"):
        _read()


def test_the_catalog_is_sorted_and_must_name_each_measurement_once(monkeypatch):
    """Sort the catalog, and reject an empty catalog or a repeated name."""
    replies = [
        {"measurements": ["b", "a"]},
        {"measurements": []},
        {"measurements": ["a", "a"]},
    ]
    monkeypatch.setattr(public_pages, "request_json", lambda url: replies.pop(0))
    assert public_pages.measurement_catalog() == ["a", "b"]
    for _ in range(2):
        with pytest.raises(ValueError, match="measurement catalog"):
            public_pages.measurement_catalog()
