"""Tests for the canonical authenticated InfluxDB line-write transport."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request

from dashboard.influxdb import write_transport


class _Response(BytesIO):
    """Provide the context-manager and status surface returned by urlopen."""

    status = 204

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_post_payload_owns_authenticated_request_shape(monkeypatch) -> None:
    """Send the caller's exact endpoint, payload, and content type."""

    observed: dict[str, object] = {}

    def open_request(request: Request, *, timeout: int) -> _Response:
        observed.update(request=request, timeout=timeout)
        return _Response(b"accepted")

    monkeypatch.setattr(write_transport, "urlopen", open_request)

    response = write_transport.post_payload(
        "https://influx.example/api/v2/delete?org=IHV&bucket=ihv",
        token="secret-token",
        payload=b'{"predicate": "_measurement=soil"}',
        content_type="application/json",
        timeout=42,
        user_agent="IHV recovery",
    )

    request = observed["request"]
    assert isinstance(request, Request)
    assert request.full_url.endswith("org=IHV&bucket=ihv")
    assert request.get_method() == "POST"
    assert request.data == b'{"predicate": "_measurement=soil"}'
    assert request.get_header("Authorization") == "Token secret-token"
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("User-agent") == "IHV recovery"
    assert observed["timeout"] == 42
    assert response == write_transport.InfluxResponse(204, b"accepted")


def test_post_line_protocol_preserves_http_error_status_and_body(monkeypatch) -> None:
    """Return rejected write evidence for caller-owned domain diagnostics."""

    def reject(request: Request, *, timeout: int) -> _Response:
        del timeout
        raise HTTPError(request.full_url, 422, "unprocessable", {}, BytesIO(b"bad row"))

    monkeypatch.setattr(write_transport, "urlopen", reject)

    response = write_transport.post_line_protocol(
        "https://influx.example/api/v2/write",
        token="secret-token",
        payload=b"invalid",
        timeout=30,
    )

    assert response == write_transport.InfluxResponse(422, b"bad row")


def test_post_line_protocol_selects_the_canonical_media_type(monkeypatch) -> None:
    """Keep line writes as a narrow adapter over authenticated payload POSTs."""

    calls: list[dict[str, object]] = []

    def post_payload(endpoint: str, **kwargs: object) -> write_transport.InfluxResponse:
        calls.append({"endpoint": endpoint, **kwargs})
        return write_transport.InfluxResponse(204, b"")

    monkeypatch.setattr(write_transport, "post_payload", post_payload)

    response = write_transport.post_line_protocol(
        "https://influx.example/api/v2/write",
        token="secret-token",
        payload=b"weather value=1 2\n",
        timeout=30,
    )

    assert response == write_transport.InfluxResponse(204, b"")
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
