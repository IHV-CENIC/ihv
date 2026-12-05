"""Protect interval summaries: alignment, statistics, decoding, aliases, and admission."""

from datetime import datetime, timezone
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from sensors.influxdb.public_api import server as public_server
from sensors.influxdb.public_api.query import ResponseLimit, Selection, public_rows
from sensors.influxdb.public_api.server import PublicAPI
from sensors.influxdb.public_api.summaries import SummarySelection, summarize

NOW = datetime(2026, 9, 17, tzinfo=timezone.utc)
WINDOW = "start=2026-09-16T00:00:00Z&stop=2026-09-16T03:00:00Z"
HEADER = ",result,table,_time,_value,dev_eui,device_name\n"
SENSOR_A = "24e124126f015410"
SENSOR_B = "private-eui"
ATMOS = "0+286.6+0.000+0+0+2.53+152.5+3.08+20.2+1.48+101.10+0.63+22.8-0.1-1.5+0-2.25+1."


def rows(*items: tuple[str, str, str]) -> str:
    """Build upstream CSV rows of (time, value, identity) with a private extra tag."""
    return HEADER + "".join(
        f",,0,{when},{value},{device},private-name\n" for when, value, device in items
    )


def summary(raw: str, query: str = f"measurement=temperature&{WINDOW}&interval_seconds=3600"):
    """Summarize one upstream body as the server does, from an iterable of lines."""
    return summarize(
        raw.splitlines(keepends=True), SummarySelection.parse(query, NOW), b"a" * 32
    )


def test_buckets_align_to_the_window_start_and_keep_source_times() -> None:
    """Each alias gets only its non-empty buckets with mergeable statistics."""
    result = summary(
        rows(
            ("2026-09-16T00:10:00.5Z", "20", SENSOR_A),
            ("2026-09-16T00:50:00.000000002Z", "23", SENSOR_A),
            ("2026-09-16T00:50:00.000000001Z", "21", SENSOR_A),
            ("2026-09-16T02:30:00Z", "24", SENSOR_A),
            ("2026-09-16T01:15:00Z", "10", SENSOR_B),
        )
    )
    assert result["interval_seconds"] == 3600
    assert result["start"] == "2026-09-16T00:00:00+00:00"
    assert "private" not in json.dumps(result)
    by_sensor = {series["sensor"]: series["buckets"] for series in result["series"]}
    assert [series["sensor"] for series in result["series"]] == sorted(by_sensor)
    alias = public_rows(
        rows(("2026-09-16T00:10:00Z", "1", SENSOR_A)), Selection.parse(WINDOW, NOW), b"a" * 32
    )["readings"][0]["sensor"]
    first, last = by_sensor[alias]
    assert first == {
        "start": "2026-09-16T00:00:00+00:00",
        "count": 3,
        "mean": pytest.approx(64 / 3),
        "min": 20.0,
        "max": 23.0,
        "first_time": "2026-09-16T00:10:00.5Z",
        "last_time": "2026-09-16T00:50:00.000000002Z",
        "last_value": 23.0,
    }
    assert last["start"] == "2026-09-16T02:00:00+00:00"
    assert (last["count"], last["mean"], last["last_value"]) == (1, 24.0, 24.0)
    (other,) = [buckets for sensor, buckets in by_sensor.items() if sensor != alias]
    assert [bucket["start"] for bucket in other] == ["2026-09-16T01:00:00+00:00"]


def test_large_finite_values_keep_a_finite_mean() -> None:
    """A running mean cannot overflow where a sum of two large readings would."""
    result = summary(
        rows(
            ("2026-09-16T00:01:00Z", "1.5e308", SENSOR_A),
            ("2026-09-16T00:02:00Z", "1.5e308", SENSOR_A),
        )
    )
    assert result["series"][0]["buckets"][0]["mean"] == 1.5e308
    opposite = summary(
        rows(
            ("2026-09-16T00:01:00Z", "-1.5e308", SENSOR_A),
            ("2026-09-16T00:02:00Z", "1.5e308", SENSOR_A),
        )
    )
    assert opposite["series"][0]["buckets"][0]["mean"] == 0.0


def test_decoded_measurements_are_decoded_before_summary() -> None:
    """ATMOS frames become scalars, and malformed frames are omitted, as in readings."""
    result = summary(
        HEADER
        + f',,0,2026-09-16T00:05:00Z,"{ATMOS}",{SENSOR_A},x\n'
        + f",,0,2026-09-16T00:06:00Z,not-a-frame,{SENSOR_A},x\n",
        f"measurement=atmos_air_temperature_c&{WINDOW}&interval_seconds=3600",
    )
    (bucket,) = result["series"][0]["buckets"]
    assert (bucket["count"], bucket["mean"]) == (1, 20.2)


def test_purpleair_aliases_match_the_readings_aliases() -> None:
    """PurpleAir identities keep their provider prefix in both endpoints."""
    raw = ",result,table,_time,_value,sensor_index\n,,0,2026-09-16T00:05:00Z,71.5,123456\n"
    query = f"measurement=purpleair_temperature_f&{WINDOW}"
    reading = public_rows(raw, Selection.parse(query, NOW), b"a" * 32)["readings"][0]
    result = summarize(
        raw.splitlines(keepends=True),
        SummarySelection.parse(query + "&interval_seconds=900", NOW),
        b"a" * 32,
    )
    assert result["series"][0]["sensor"] == reading["sensor"]


@pytest.mark.parametrize(
    "body",
    [
        rows(("2026-09-16T00:05:00Z", "NaN", SENSOR_A)),
        rows(("2026-09-16T00:05:00Z", "private-text", SENSOR_A)),
        rows(("2026-09-16T03:00:00Z", "1", SENSOR_A)),
        rows(("2026-09-15T23:59:59Z", "1", SENSOR_A)),
        rows(("2026-09-16T00:05:00Z", "1", "")),
        ",error,reference\n,private failure,1\n",
    ],
)
def test_invalid_upstream_rows_fail_closed(body: str) -> None:
    """Non-finite values, text, rows outside the window, and errors stop the summary."""
    with pytest.raises(ValueError):
        summary(body)


def test_repeated_headers_are_not_data() -> None:
    """Influx repeats the header between tables, which must not count as a reading."""
    raw = rows(("2026-09-16T00:05:00Z", "1", SENSOR_A)) + "\n" + HEADER
    assert summary(raw)["series"][0]["buckets"][0]["count"] == 1


@pytest.mark.parametrize(
    "query",
    [
        f"measurement=temperature&{WINDOW}&interval_seconds=59",
        f"measurement=temperature&{WINDOW}&interval_seconds=86401",
        f"measurement=temperature&{WINDOW}&interval_seconds=1.5",
        f"measurement=temperature&{WINDOW}&interval_seconds=%2B3600",
        f"measurement=temperature&{WINDOW}&interval_seconds=%203600",
        f"measurement=temperature&{WINDOW}&interval_seconds=3_600",
        f"measurement=temperature&{WINDOW}&interval_seconds=%EF%BC%93%EF%BC%96%EF%BC%90%EF%BC%90",
        f"measurement=temperature&{WINDOW}&interval_seconds=3600&interval_seconds=60",
        f"measurement=temperature&{WINDOW}&limit=10",
        "measurement=temperature&start=2026-08-01T00:00:00Z&stop=2026-09-16T00:00:00Z",
        "measurement=temperature&start=2026-08-16T00:00:00Z&stop=2026-09-16T00:00:00Z"
        "&interval_seconds=60",
        f"measurement=dev_eui&{WINDOW}",
    ],
)
def test_selection_rejects_unbounded_or_unknown_parameters(query: str) -> None:
    """Intervals stay within 1 minute to 1 day and at most 10,000 buckets per alias."""
    with pytest.raises(ValueError):
        SummarySelection.parse(query, NOW)


def test_flux_reads_the_readings_source_without_sorting_or_paging() -> None:
    """Summaries read the same filtered source and leave order to the summary."""
    selection = SummarySelection.parse(
        f"measurement=temperature&{WINDOW}&interval_seconds=300", NOW
    )
    readings = Selection.parse(f"measurement=temperature&{WINDOW}", NOW).flux()
    flux = selection.flux()
    assert flux in readings
    assert "sort(" not in flux and "limit(" not in flux
    assert selection.interval_seconds == 300


def upstream_server(body: bytes) -> ThreadingHTTPServer:
    """Serve one fixed standby response on a local port."""

    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Keep test output free of request bodies."""

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_summary_route_streams_the_standby_response() -> None:
    """The route returns summaries from a real upstream HTTP response."""
    upstream = upstream_server(rows(("2026-09-16T00:05:00Z", "7", SENSOR_A)).encode())
    try:
        api = PublicAPI("token", b"a" * 32, host=f"http://127.0.0.1:{upstream.server_port}")
        status, body = api.get(
            f"/anonymous/v1/summaries?measurement=temperature&{WINDOW}&interval_seconds=3600"
        )
        assert status == 200
        assert body["series"][0]["buckets"][0]["mean"] == 7.0
        assert api.get("/anonymous/v1/summaries?interval_seconds=oops")[0] == 400
    finally:
        upstream.shutdown()
        upstream.server_close()


def test_summary_response_limit_is_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    """A standby body over the summary limit fails with a redacted 502 and a metric."""
    monkeypatch.setattr(public_server, "SUMMARY_MAX_RESPONSE_BYTES", 64)
    many = [("2026-09-16T00:05:00Z", "7", SENSOR_A)] * 10
    upstream = upstream_server(rows(*many).encode())
    try:
        api = PublicAPI("token", b"a" * 32, host=f"http://127.0.0.1:{upstream.server_port}")
        status, body = api.get(f"/anonymous/v1/summaries?{WINDOW}&interval_seconds=3600")
        assert status == 502 and "private" not in json.dumps(body)
        assert b'stage="body",reason="response_limit"} 1' in api.metrics()
    finally:
        upstream.shutdown()
        upstream.server_close()


def test_summaries_have_their_own_query_capacity() -> None:
    """Busy summaries return 429 without taking the readings capacity."""
    api = PublicAPI("token", b"a" * 32, concurrency=1, summary_concurrency=1)
    assert api.summary_slots.acquire(blocking=False)
    try:
        assert api.get(f"/anonymous/v1/summaries?{WINDOW}")[0] == 429
        assert api.slots.acquire(blocking=False)
        api.slots.release()
    finally:
        api.summary_slots.release()


def test_matric_frames_are_decoded_before_summary() -> None:
    """Both matric fields come from one decoded frame, and faults are omitted."""
    raw = (
        HEADER
        + f",,0,2026-09-16T00:05:00Z,0-536.5+26.0,{SENSOR_A},x\n"
        + f",,0,2026-09-16T00:10:00Z,-500.5 24.,{SENSOR_A},x\n"
        + f",,0,2026-09-16T00:15:00Z,fault,{SENSOR_A},x\n"
    )
    potential = summary(raw, f"measurement=matric_potential_kpa&{WINDOW}")
    temperature = summary(raw, f"measurement=matric_temperature_c&{WINDOW}")
    (bucket,) = potential["series"][0]["buckets"]
    assert (bucket["count"], bucket["min"], bucket["max"]) == (2, -536.5, -500.5)
    assert temperature["series"][0]["buckets"][0]["mean"] == 25.0


def test_equal_times_take_the_larger_value_as_last() -> None:
    """At an equal time the larger value is last, whatever the upstream row order."""
    for order in ((5, 9), (9, 5)):
        body = rows(*(("2026-09-16T00:05:00Z", str(value), SENSOR_A) for value in order))
        assert summary(body)["series"][0]["buckets"][0]["last_value"] == 9.0


def test_total_interval_cap_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Many aliases cannot grow memory past the cap across all series."""
    from sensors.influxdb.public_api import summaries

    monkeypatch.setattr(summaries, "MAX_TOTAL_BUCKETS", 2)
    body = rows(*((f"2026-09-16T00:0{i}:00Z", "1", f"device-{i}") for i in range(3)))
    with pytest.raises(ResponseLimit):
        summary(body)


def test_interval_cap_counts_as_a_response_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """A dense query is a size limit in the metrics, not an invalid standby response."""
    from sensors.influxdb.public_api import summaries

    monkeypatch.setattr(summaries, "MAX_TOTAL_BUCKETS", 1)
    body = rows(*((f"2026-09-16T00:0{i}:00Z", "1", f"device-{i}") for i in range(2)))
    upstream = upstream_server(body.encode())
    try:
        api = PublicAPI("token", b"a" * 32, host=f"http://127.0.0.1:{upstream.server_port}")
        assert api.get(f"/anonymous/v1/summaries?{WINDOW}")[0] == 502
        assert b'stage="body",reason="response_limit"} 1' in api.metrics()
    finally:
        upstream.shutdown()
        upstream.server_close()


def test_summary_stream_deadline_is_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    """A stream past its total deadline fails as a timeout with a redacted 502."""
    monkeypatch.setattr(public_server, "SUMMARY_DEADLINE_SECONDS", -1.0)
    upstream = upstream_server(rows(("2026-09-16T00:05:00Z", "7", SENSOR_A)).encode())
    try:
        api = PublicAPI("token", b"a" * 32, host=f"http://127.0.0.1:{upstream.server_port}")
        assert api.get(f"/anonymous/v1/summaries?{WINDOW}")[0] == 502
        assert b'stage="body",reason="timeout"} 1' in api.metrics()
    finally:
        upstream.shutdown()
        upstream.server_close()


@pytest.mark.parametrize("route", ["readings", "summaries"])
def test_a_cut_upstream_stream_returns_502(route: str) -> None:
    """A body shorter than its declared length is a transport failure, not a crash."""

    class Short(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Keep test output free of request bodies."""

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Length", "100000")
            self.end_headers()
            self.wfile.write(HEADER.encode())

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Short)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    try:
        api = PublicAPI("token", b"a" * 32, host=f"http://127.0.0.1:{upstream.server_port}")
        assert api.get(f"/anonymous/v1/{route}?{WINDOW}")[0] == 502
        assert b'stage="body",reason="transport"} 1' in api.metrics()
    finally:
        upstream.shutdown()
        upstream.server_close()
