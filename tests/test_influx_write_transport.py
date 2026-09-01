"""Tests for the canonical authenticated InfluxDB line-write transport."""

from __future__ import annotations

from pathlib import Path

from dashboard.http_transport import HttpResponse
from dashboard.influxdb import write_transport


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
        }
    ]


def test_all_line_write_consumers_use_the_direct_transport_owner() -> None:
    """Keep request construction out of recovery policy and report owners."""

    repository = Path(__file__).resolve().parents[1]
    consumers = (
        "dashboard/chirpstack/backfill_atmos41_influx.py",
        "dashboard/chirpstack/sync_influxdb_integration_token.py",
        "dashboard/influxdb/dragino_numeric_mutation.py",
        "dashboard/influxdb/fleet_backfill_influx.py",
        "dashboard/influxdb/replay_primary_device_window.py",
        "dashboard/purpleair/influxdb_sink.py",
    )
    for relative_path in consumers:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "from dashboard.influxdb.write_transport import" in source
        assert "post_line_protocol" in source
        assert '"text/plain; charset=utf-8"' not in source

    mutation_source = (
        repository / "dashboard/influxdb/dragino_numeric_mutation.py"
    ).read_text(encoding="utf-8")
    assert "post_payload" in mutation_source
    assert "urlopen" not in mutation_source
    assert "Request(" not in mutation_source
    assert "InfluxResponse" not in write_transport.__dict__
