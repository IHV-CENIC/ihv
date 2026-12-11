"""Keep upstream failure phase and latency visible without exposing request data."""

from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest

from sensors.influxdb.public_api.server import PublicAPI


QUERY = (
    "/anonymous/v1/readings?measurement=temperature&start=2026-01-01T00:00:00Z"
    "&stop=2026-01-02T00:00:00Z"
)


@pytest.mark.parametrize(
    "where,error,stage,reason",
    [
        ("open", TimeoutError("PRIVATE"), "headers", "timeout"),
        ("open", URLError(TimeoutError("PRIVATE")), "headers", "timeout"),
        ("open", URLError(OSError("PRIVATE")), "headers", "transport"),
        ("body", TimeoutError("PRIVATE"), "body", "timeout"),
        ("body", OSError("PRIVATE"), "body", "transport"),
    ],
)
def test_failure_metrics_preserve_phase_and_private_response(
    monkeypatch, where, error, stage, reason
):
    """Count each upstream failure by stage and reason and keep its error text private."""
    api = PublicAPI("PRIVATE_TOKEN", b"a" * 32)

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, *args):
            raise error

        readinto = read

    class Opener:
        def open(self, *args, **kwargs):
            if where == "open":
                raise error
            return Response()

    monkeypatch.setattr("sensors.influxdb.public_api.server.build_opener", lambda *a: Opener())
    status, body = api.get(QUERY)
    assert status == 502
    assert "PRIVATE" not in str(body)
    metrics = api.metrics().decode()
    assert f'upstream_failures_total{{stage="{stage}",reason="{reason}"}} 1' in metrics
    assert "ihv_influx_public_upstream_in_flight 0" in metrics
    assert "ihv_influx_public_upstream_duration_seconds_count 1" in metrics
    assert "PRIVATE" not in metrics


def test_http_error_body_is_closed_and_status_detail_remains_private(monkeypatch):
    """Close an upstream HTTP error body and keep its status detail out of metrics."""
    fp = BytesIO(b"PRIVATE")
    error = HTTPError("http://PRIVATE", 503, "PRIVATE", {}, fp)

    class Opener:
        def open(self, *a, **kw):
            raise error

    monkeypatch.setattr("sensors.influxdb.public_api.server.build_opener", lambda *a: Opener())
    api = PublicAPI("PRIVATE", b"a" * 32)
    assert api.get(QUERY)[0] == 502
    assert fp.closed
    metrics = api.metrics().decode()
    assert 'upstream_failures_total{stage="headers",reason="http"} 1' in metrics
    assert "PRIVATE" not in metrics


def test_idle_metrics_export_zero_failure_series():
    """Export zero-valued failure, in-flight, and latency series before any query."""
    metrics = PublicAPI("PRIVATE", b"a" * 32).metrics().decode()
    assert 'upstream_failures_total{stage="headers",reason="timeout"} 0' in metrics
    assert "ihv_influx_public_upstream_in_flight 0" in metrics
    assert "ihv_influx_public_upstream_duration_seconds_count 0" in metrics


def test_success_counts_latency_without_failure(monkeypatch):
    """Count latency for a successful query and leave every failure series at zero."""
    raw = (
        ",result,table,_time,_value,dev_eui\n,,0,2026-01-01T01:00:00Z,12.5,PRIVATE\n"
    ).encode()

    class Response(BytesIO):
        """A complete body with no declared length, as a chunked standby reply."""

        length = None

    class Opener:
        def open(self, *a, **kw):
            return Response(raw)

    monkeypatch.setattr("sensors.influxdb.public_api.server.build_opener", lambda *a: Opener())
    api = PublicAPI("PRIVATE", b"a" * 32)
    status, body = api.get(QUERY)
    assert status == 200
    assert body["readings"][0]["value"] == 12.5
    metrics = api.metrics().decode()
    assert "upstream_duration_seconds_count 1" in metrics
    assert "upstream_in_flight 0" in metrics
    assert all(
        line.endswith(" 0")
        for line in metrics.splitlines()
        if line.startswith("ihv_influx_public_upstream_failures_total{")
    )
    assert "PRIVATE" not in metrics


@pytest.mark.parametrize(
    "raw,reason", [(b"\xff", "invalid_response"), (b"x" * 11, "response_limit")]
)
def test_body_validation_failure_has_bounded_reason(monkeypatch, raw, reason):
    """Label an oversize or undecodable upstream body with its fixed stage and reason."""

    class Response(BytesIO):
        """A complete body with no declared length, as a chunked standby reply."""

        length = None

    class Opener:
        def open(self, *a, **kw):
            return Response(raw)

    monkeypatch.setattr("sensors.influxdb.public_api.server.build_opener", lambda *a: Opener())
    monkeypatch.setattr("sensors.influxdb.public_api.server.MAX_RESPONSE_BYTES", 10)
    api = PublicAPI("PRIVATE", b"a" * 32)
    assert api.get(QUERY)[0] == 502
    stage = "body" if reason == "response_limit" else "decode"
    assert (
        f'upstream_failures_total{{stage="{stage}",reason="{reason}"}} 1'
        in api.metrics().decode()
    )


def test_active_query_is_visible_until_upstream_finishes(monkeypatch):
    """Report a query as in flight until its upstream body read finishes."""
    import threading

    entered, release = threading.Event(), threading.Event()
    raw = b",result,table,_time,_value,dev_eui\n,,0,2026-01-01T01:00:00Z,12.5,PRIVATE\n"

    class Response(BytesIO):
        """Hold the body read until the test has seen the active query."""

        length = None

        def readinto(self, buffer):
            entered.set()
            assert release.wait(2)
            return super().readinto(buffer)

    class Opener:
        def open(self, *a, **kw):
            return Response(raw)

    monkeypatch.setattr("sensors.influxdb.public_api.server.build_opener", lambda *a: Opener())
    api = PublicAPI("PRIVATE", b"a" * 32)
    outcomes = []
    thread = threading.Thread(target=lambda: outcomes.append(api.get(QUERY)[0]))
    thread.start()
    try:
        assert entered.wait(2)
        assert "upstream_in_flight 1" in api.metrics().decode()
    finally:
        release.set()
        thread.join(timeout=2)
    assert outcomes == [200]
    assert "upstream_in_flight 0" in api.metrics().decode()
