"""Tests for the canonical authenticated InfluxDB line-write transport."""

from __future__ import annotations

import io
from pathlib import Path
import ssl

import pytest

from sensors.transport import http_transport
from sensors.transport.http_transport import HttpResponse
from sensors.influxdb import write_transport


def test_post_payload_owns_authenticated_request_shape(monkeypatch) -> None:
    """Send the caller's exact endpoint, payload, and content type."""

    observed: dict[str, object] = {}

    def post_bytes(endpoint: str, **kwargs: object) -> HttpResponse:
        observed.update(endpoint=endpoint, **kwargs)
        return HttpResponse(204, b"accepted")

    monkeypatch.setattr(write_transport, "_post_bytes", post_bytes)

    response = write_transport.post_payload(
        "https://influx.example/api/v2/delete?org=IHV&bucket=ihv",
        token="secret-token",
        payload=b'{"predicate": "_measurement=soil"}',
        content_type="application/json",
        timeout=42,
        user_agent="IHV recovery",
    )

    assert str(observed["endpoint"]).endswith("org=IHV&bucket=ihv")
    assert observed["payload"] == b'{"predicate": "_measurement=soil"}'
    assert observed["headers"] == {
        "Authorization": "Token secret-token",
        "Content-Type": "application/json",
        "User-Agent": "IHV recovery",
    }
    assert observed["timeout_seconds"] == 42
    assert response == HttpResponse(204, b"accepted")


def test_post_line_protocol_preserves_http_error_status_and_body(monkeypatch) -> None:
    """Return rejected write evidence for caller-owned domain diagnostics."""

    def reject(_endpoint: str, **_kwargs: object) -> HttpResponse:
        return HttpResponse(422, b"bad row")

    monkeypatch.setattr(write_transport, "_post_bytes", reject)

    response = write_transport.post_line_protocol(
        "https://influx.example/api/v2/write",
        token="secret-token",
        payload=b"invalid",
        timeout=30,
    )

    assert response == HttpResponse(422, b"bad row")


def test_post_line_protocol_selects_the_canonical_media_type(monkeypatch) -> None:
    """Keep line writes as a narrow adapter over authenticated payload POSTs."""

    calls: list[dict[str, object]] = []

    def post_payload(endpoint: str, **kwargs: object) -> HttpResponse:
        calls.append({"endpoint": endpoint, **kwargs})
        return HttpResponse(204, b"")

    monkeypatch.setattr(write_transport, "post_payload", post_payload)

    response = write_transport.post_line_protocol(
        "https://influx.example/api/v2/write",
        token="secret-token",
        payload=b"weather value=1 2\n",
        timeout=30,
    )

    assert response == HttpResponse(204, b"")
    assert calls == [
        {
            "endpoint": "https://influx.example/api/v2/write",
            "token": "secret-token",
            "payload": b"weather value=1 2\n",
            "content_type": "text/plain; charset=utf-8",
            "timeout": 30,
            "user_agent": None,
            "ssl_context": None,
        }
    ]


def test_bucket_write_endpoint_owns_the_v2_write_url_shape() -> None:
    """Encode the destination once, whatever trailing slash the base URL carries."""

    assert (
        write_transport.bucket_write_endpoint(
            "https://influx.example/",
            org="IHV org",
            bucket="ihv",
            precision="ns",
        )
        == "https://influx.example/api/v2/write?org=IHV+org&bucket=ihv&precision=ns"
    )
    assert write_transport.bucket_write_endpoint(
        "https://influx.example",
        org="IHV",
        bucket="ihv",
        precision="ms",
    ).endswith("precision=ms")


def test_write_bucket_lines_accepts_only_the_no_content_status(monkeypatch) -> None:
    """Send one nanosecond write and name the writer when InfluxDB rejects it."""

    calls: list[dict[str, object]] = []

    def post_line_protocol(endpoint: str, **kwargs: object) -> HttpResponse:
        calls.append({"endpoint": endpoint, **kwargs})
        return HttpResponse(204, b"")

    monkeypatch.setattr(write_transport, "post_line_protocol", post_line_protocol)

    assert (
        write_transport.write_bucket_lines(
            "https://influx.example/",
            token="secret-token",
            org="IHV",
            bucket="ihv",
            payload=b"weather value=1 2\n",
            timeout=60,
            description="test write",
        )
        == 204
    )
    assert calls == [
        {
            "endpoint": "https://influx.example/api/v2/write?org=IHV&bucket=ihv&precision=ns",
            "token": "secret-token",
            "payload": b"weather value=1 2\n",
            "timeout": 60,
        }
    ]


def test_write_bucket_lines_truncates_the_rejection_body(monkeypatch) -> None:
    """Report the writer and status without copying a whole rejected batch into logs."""

    monkeypatch.setattr(
        write_transport,
        "post_line_protocol",
        lambda _endpoint, **_kwargs: HttpResponse(422, b"x" * 900),
    )

    with pytest.raises(ValueError) as rejection:
        write_transport.write_bucket_lines(
            "https://influx.example",
            token="secret-token",
            org="IHV",
            bucket="ihv",
            payload=b"invalid",
            timeout=60,
            description="numeric rebuild write",
        )

    message = str(rejection.value)
    assert message.startswith("numeric rebuild write returned HTTP 422: ")
    assert message.count("x") == 500


def test_all_line_write_consumers_use_the_direct_transport_owner() -> None:
    """Keep request construction out of recovery policy and report owners."""

    repository = Path(__file__).resolve().parents[3]
    bucket_writers = (
        "sensors/replay/dragino_numeric/mutation.py",
        "sensors/replay/fleet/influx.py",
        "sensors/replay/primary_device_window.py",
    )
    endpoint_owners = (
        "sensors/replay/atmos41/backfill_influx.py",
        "sensors/chirpstack/integrations/sync_influxdb_integration_token.py",
        "sensors/purpleair/influxdb_sink.py",
    )
    for relative_path in (*bucket_writers, *endpoint_owners):
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "from sensors.influxdb.write_transport import" in source
        assert '"text/plain; charset=utf-8"' not in source

    for relative_path in bucket_writers:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "write_bucket_lines" in source
        assert "post_line_protocol" not in source
        assert "/api/v2/write" not in source

    for relative_path in endpoint_owners:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "post_line_protocol" in source

    purpleair_source = (repository / "sensors/purpleair/influxdb_sink.py").read_text(
        encoding="utf-8"
    )
    assert "bucket_write_endpoint" in purpleair_source
    assert "/api/v2/write" not in purpleair_source

    mutation_source = (repository / "sensors/replay/dragino_numeric/mutation.py").read_text(
        encoding="utf-8"
    )
    assert "post_payload" in mutation_source
    assert "urlopen" not in mutation_source
    assert "Request(" not in mutation_source
    assert "InfluxResponse" not in write_transport.__dict__


def test_post_line_protocol_sends_the_callers_tls_context(monkeypatch) -> None:
    """A write to an endpoint with a private CA uses the context that trusts that CA."""

    calls: list[dict[str, object]] = []

    def urlopen(request: object, **kwargs: object) -> io.BytesIO:
        calls.append(kwargs)
        response = io.BytesIO(b"")
        response.status = 204  # type: ignore[attr-defined]
        return response

    monkeypatch.setattr(http_transport, "urlopen", urlopen)
    tls = ssl.create_default_context()

    response = write_transport.post_line_protocol(
        "https://influx.example/api/v2/write",
        token="read-token",
        payload=b"",
        timeout=20,
        ssl_context=tls,
    )

    assert response == HttpResponse(204, b"")
    assert calls == [{"timeout": 20, "context": tls}]
