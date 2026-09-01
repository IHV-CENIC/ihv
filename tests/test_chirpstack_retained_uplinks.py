"""Protect the shared retained-uplink selection boundary."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
import json
from types import SimpleNamespace

import grpc
import pytest

from dashboard.chirpstack import retained_uplinks
from dashboard.chirpstack.client import ChirpStackSettings


class _StreamError(grpc.RpcError):
    """Expose one deterministic gRPC status from a fake stream."""

    def __init__(self, status: grpc.StatusCode) -> None:
        self._status = status

    def code(self) -> grpc.StatusCode:
        """Return the configured stream status."""

        return self._status


class _FailingStream:
    """Yield fixture events before terminating with one gRPC status."""

    def __init__(self, events: list[SimpleNamespace], status: grpc.StatusCode) -> None:
        self._events = events
        self._status = status

    def __iter__(self) -> Iterator[SimpleNamespace]:
        yield from self._events
        raise _StreamError(self._status)


def _settings() -> ChirpStackSettings:
    """Return non-secret settings suitable for the patched client boundary."""

    return ChirpStackSettings("http://localhost:8080", "secret", "tenant")


def test_latest_retained_uplink_preserves_timestamp_ordering_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep whole-millisecond and full-datetime ordering explicit for their audits."""

    captured: list[tuple[str, float]] = []
    stream = [
        SimpleNamespace(description="join", body="{}"),
        SimpleNamespace(description="up", body="[]"),
        SimpleNamespace(description="up", body=json.dumps({"other": "invalid"})),
        SimpleNamespace(
            description="up",
            body=json.dumps({"time": "2026-08-04T06:44:50.100100Z", "fCnt": 10}),
        ),
        SimpleNamespace(
            description="up",
            body=json.dumps({"time": "2026-08-04T06:44:50.100900Z", "fCnt": 11}),
        ),
    ]

    class _FakeClient:
        """Capture each device-event request and return the fixture rows."""

        def stream_device_events(
            self,
            dev_eui: str,
            *,
            timeout: float,
        ) -> list[SimpleNamespace]:
            captured.append((dev_eui, timeout))
            return stream

    monkeypatch.setattr(retained_uplinks, "ChirpStackClient", lambda _settings: _FakeClient())

    milliseconds = retained_uplinks.latest_retained_uplink(
        _settings(),
        dev_eui="apogee-dev-eui",
        timeout_seconds=2.5,
        ordering="milliseconds",
    )
    full_datetime = retained_uplinks.latest_retained_uplink(
        _settings(),
        dev_eui="em500-dev-eui",
        timeout_seconds=3,
        ordering="datetime",
    )

    assert milliseconds is not None and milliseconds["fCnt"] == 10
    assert full_datetime is not None and full_datetime["fCnt"] == 11
    assert captured == [("apogee-dev-eui", 2.5), ("em500-dev-eui", 3)]


def test_latest_retained_uplink_keeps_boundary_event_on_expected_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply an inclusive lower bound and keep evidence collected before the deadline."""

    stream = _FailingStream(
        [
            SimpleNamespace(
                description="up",
                body=json.dumps({"time": "2026-08-05T18:39:49.399999Z", "fCnt": 1}),
            ),
            SimpleNamespace(
                description="up",
                body=json.dumps({"time": "2026-08-05T18:39:49.400000Z", "fCnt": 2}),
            ),
        ],
        grpc.StatusCode.DEADLINE_EXCEEDED,
    )
    monkeypatch.setattr(
        retained_uplinks,
        "ChirpStackClient",
        lambda _settings: SimpleNamespace(
            stream_device_events=lambda *_args, **_kwargs: stream
        ),
    )

    latest = retained_uplinks.latest_retained_uplink(
        _settings(),
        dev_eui="em500-dev-eui",
        timeout_seconds=5,
        ordering="datetime",
        not_before=datetime.fromisoformat("2026-08-05T18:39:49.400000+00:00"),
    )

    assert latest is not None and latest["fCnt"] == 2


def test_latest_retained_uplink_propagates_unexpected_stream_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not turn authentication or transport failures into missing evidence."""

    stream = _FailingStream([], grpc.StatusCode.UNAUTHENTICATED)
    monkeypatch.setattr(
        retained_uplinks,
        "ChirpStackClient",
        lambda _settings: SimpleNamespace(
            stream_device_events=lambda *_args, **_kwargs: stream
        ),
    )

    with pytest.raises(_StreamError):
        retained_uplinks.latest_retained_uplink(
            _settings(),
            dev_eui="device",
            timeout_seconds=1,
            ordering="datetime",
        )


def test_latest_retained_uplink_returns_none_without_valid_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Leave caller-specific missing-evidence diagnostics to each audit."""

    monkeypatch.setattr(
        retained_uplinks,
        "ChirpStackClient",
        lambda _settings: SimpleNamespace(
            stream_device_events=lambda *_args, **_kwargs: [
                SimpleNamespace(description="join", body="{}")
            ]
        ),
    )

    assert (
        retained_uplinks.latest_retained_uplink(
            _settings(),
            dev_eui="device",
            timeout_seconds=1,
            ordering="datetime",
        )
        is None
    )


def test_retained_uplink_selection_has_one_public_owner() -> None:
    """Keep the retired audit-specific selection surfaces absent."""

    assert retained_uplinks.__all__ == ["latest_retained_uplink"]
