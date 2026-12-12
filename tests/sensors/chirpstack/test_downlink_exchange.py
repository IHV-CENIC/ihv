"""Verify the guarded downlink exchange: call order, refusals, and stream cleanup."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from pathlib import Path
import re

import grpc
import pytest

from sensors.chirpstack import downlink_exchange as exchange
from sensors.chirpstack.history_recovery import DownlinkQuery

QUERY = DownlinkQuery(f_port=85, payload=bytes.fromhex("ff28ff"), maximum_records=0)


class _StreamError(grpc.RpcError):
    """Stand in for a ChirpStack stream that ends with one status code."""

    def __init__(self, code: grpc.StatusCode) -> None:
        self._code = code

    def code(self) -> grpc.StatusCode:
        """Return the status code that ended the stream."""

        return self._code


class _Stream:
    """Yield fixed events, then end or fail, and record cancellation."""

    def __init__(self, events: list[object], error: grpc.RpcError | None = None) -> None:
        self.events = events
        self.error = error
        self.cancelled = False

    def __iter__(self) -> Iterator[object]:
        yield from self.events
        if self.error is not None:
            raise self.error

    def cancel(self) -> None:
        """Record that the subscription was cancelled."""

        self.cancelled = True


class _Client:
    """Record the order of queue, stream, and enqueue calls."""

    def __init__(self, *, queued: int = 0, enqueue_error: Exception | None = None) -> None:
        self.queued = queued
        self.enqueue_error = enqueue_error
        self.calls: list[str] = []
        self.stream = _Stream([])

    def queue_count(self, dev_eui: str) -> int:
        """Return the configured queue size."""

        self.calls.append(f"queue_count {dev_eui}")
        return self.queued

    def stream_device_events(self, dev_eui: str, *, timeout: float) -> _Stream:
        """Return the prepared stream."""

        self.calls.append(f"stream {dev_eui} {timeout}")
        return self.stream

    def enqueue(self, dev_eui: str, query: DownlinkQuery, *, confirmed: bool) -> str:
        """Return a fixed queue item, or fail when the test asks."""

        self.calls.append(f"enqueue {dev_eui} {query.payload.hex()} {confirmed}")
        if self.enqueue_error is not None:
            raise self.enqueue_error
        return "queue-item"


def _open(client: _Client) -> AbstractContextManager[exchange.DownlinkExchange]:
    """Open one confirmed status exchange against the fake client."""

    return exchange.open_downlink_exchange(
        client,  # type: ignore[arg-type]
        "a1",
        QUERY,
        confirmed=True,
        capture_timeout=30.0,
        label="CO2-1",
    )


def test_open_listens_before_it_enqueues_and_cancels_at_the_end() -> None:
    """Listen before the downlink exists, so no response can arrive unseen."""

    client = _Client()

    with _open(client) as exchange:
        assert client.calls == ["queue_count a1", "stream a1 30.0", "enqueue a1 ff28ff True"]
        assert exchange.events is client.stream
        assert exchange.queue_item_id == "queue-item"
        assert exchange.started_at.tzinfo is not None
        assert not client.stream.cancelled

    assert client.stream.cancelled


def test_open_refuses_a_device_with_queued_downlinks() -> None:
    """Name the device and its queue size, and open no stream."""

    client = _Client(queued=2)

    with pytest.raises(ValueError, match="^CO2-1 queue is not empty: 2$"), _open(client):
        pass

    assert client.calls == ["queue_count a1"]


def test_open_cancels_the_stream_when_the_enqueue_fails() -> None:
    """Leave no open subscription behind a failed enqueue."""

    client = _Client(enqueue_error=_StreamError(grpc.StatusCode.UNAVAILABLE))

    with pytest.raises(grpc.RpcError), _open(client):
        pass

    assert client.stream.cancelled


def test_open_cancels_the_stream_when_the_caller_fails_before_the_capture() -> None:
    """A failure between the enqueue and the capture ends the stream before its deadline."""

    client = _Client()

    with pytest.raises(RuntimeError, match="tenant lookup failed"), _open(client):
        raise RuntimeError("tenant lookup failed")

    assert client.stream.cancelled


def test_consume_stops_when_the_capture_is_done_and_cancels() -> None:
    """Stop at the event that completes the capture, without reading further."""

    stream = _Stream(["a", "done", "unread"])
    seen: list[object] = []

    def consume(event: object) -> bool:
        seen.append(event)
        return event == "done"

    assert exchange.consume_device_events(stream, consume) is None
    assert seen == ["a", "done"]
    assert stream.cancelled


def test_consume_returns_the_error_that_ended_the_stream() -> None:
    """Hand a deadline or failure back so each caller applies its own policy."""

    deadline = _StreamError(grpc.StatusCode.DEADLINE_EXCEEDED)
    stream = _Stream(["a"], error=deadline)

    assert exchange.consume_device_events(stream, lambda _event: False) is deadline
    assert stream.cancelled

    ended = _Stream(["a"])
    assert exchange.consume_device_events(ended, lambda _event: False) is None
    assert ended.cancelled


def test_consume_cancels_when_the_capture_raises() -> None:
    """Cancel the stream even when an event breaks the capture contract."""

    stream = _Stream(["bad"])

    def consume(_event: object) -> bool:
        raise ValueError("malformed event")

    with pytest.raises(ValueError, match="malformed event"):
        exchange.consume_device_events(stream, consume)
    assert stream.cancelled


def test_only_the_exchange_enqueues_downlinks() -> None:
    """Keep every sensor downlink behind the queue guard and the stream-first order."""

    root = Path(__file__).resolve().parents[3]
    owner = Path(exchange.__file__).resolve()
    enqueue = re.compile(r"\.enqueue\(")
    offenders = [
        str(path.relative_to(root))
        for path in sorted((root / "sensors").rglob("*.py"))
        if path.resolve() != owner and enqueue.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []
