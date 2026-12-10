"""Send one guarded downlink and watch the device event stream for its evidence.

A downlink exchange refuses a device that already has queued downlinks. It opens the device
event stream before it enqueues the query, so no response or delivery event can arrive
before the capture listens. ``consume_device_events`` then feeds the stream to a capture
until the capture has its evidence, and it always cancels the stream. The EM500 status
probe, the Milesight history probe, and the reliability rollout start exchanges here. Each
caller keeps its own capture state machine and its policy for a stream that ends with an
error.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import grpc

from sensors.chirpstack.client import ChirpStackClient, DeviceEventStream
from sensors.chirpstack.history_recovery import DownlinkQuery


@dataclass(frozen=True)
class DownlinkExchange:
    """Hold the open event stream and the identity of one enqueued downlink.

    Attributes:
        events: The device event stream, opened before the enqueue.
        started_at: UTC instant between opening the stream and the enqueue. Captures
            reject retained events from before it.
        queue_item_id: The enqueued item, which delivery events name.
    """

    events: DeviceEventStream
    started_at: datetime
    queue_item_id: str


def start_downlink_exchange(
    client: ChirpStackClient,
    dev_eui: str,
    query: DownlinkQuery,
    *,
    confirmed: bool,
    capture_timeout: float,
    label: str,
) -> DownlinkExchange:
    """Refuse a busy device, open its event stream, and then enqueue one query.

    Args:
        client: Authenticated ChirpStack client.
        dev_eui: Device that receives the query.
        query: Downlink port and payload.
        confirmed: Whether the device must acknowledge the downlink.
        capture_timeout: Maximum event-stream duration in seconds.
        label: Device name used in the refusal message.

    Returns:
        The open stream, the capture start, and the queue item.

    Raises:
        ValueError: If the device already has queued downlinks.
        grpc.RpcError: If ChirpStack rejects a call. A failed enqueue cancels the stream.
    """

    queued = client.queue_count(dev_eui)
    if queued:
        raise ValueError(f"{label} queue is not empty: {queued}")
    events = client.stream_device_events(dev_eui, timeout=capture_timeout)
    started_at = datetime.now(timezone.utc)
    try:
        queue_item_id = client.enqueue(dev_eui, query, confirmed=confirmed)
    except BaseException:
        events.cancel()
        raise
    return DownlinkExchange(events=events, started_at=started_at, queue_item_id=queue_item_id)


def consume_device_events(
    events: DeviceEventStream,
    consume: Callable[[Any], bool],
) -> grpc.RpcError | None:
    """Feed each event to a capture until it is done, and always cancel the stream.

    Args:
        events: Open device event stream.
        consume: Records one event and returns whether the capture has its evidence.

    Returns:
        The gRPC error raised while the stream was read or an event was consumed, or
        ``None`` when the capture finished or the stream ended without an error. The
        caller decides whether the error is a timeout to record or a failure to raise.
    """

    try:
        for event in events:
            if consume(event):
                return None
    except grpc.RpcError as error:
        return error
    finally:
        events.cancel()
    return None


__all__ = ["DownlinkExchange", "consume_device_events", "start_downlink_exchange"]
