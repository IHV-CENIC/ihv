"""Select the newest retained ChirpStack uplink for runtime audits."""

from __future__ import annotations

from datetime import datetime
import json
from typing import Any, Literal

import grpc

from sensors.chirpstack.client import ChirpStackClient, ChirpStackSettings
from common.values.time_helpers import parse_rfc3339_utc, rfc3339_timestamp_ms


_TimestampOrdering = Literal["datetime", "milliseconds"]


def _is_newer_timestamp(
    candidate: str,
    current: str,
    *,
    ordering: _TimestampOrdering,
) -> bool:
    """Return whether one event timestamp sorts after the retained timestamp."""

    if ordering == "milliseconds":
        return rfc3339_timestamp_ms(candidate) > rfc3339_timestamp_ms(current)
    return parse_rfc3339_utc(candidate) > parse_rfc3339_utc(current)


def latest_retained_uplink(
    settings: ChirpStackSettings,
    *,
    dev_eui: str,
    timeout_seconds: float,
    ordering: _TimestampOrdering,
    not_before: datetime | None = None,
) -> dict[str, Any] | None:
    """Read the newest qualifying uplink from one retained device-event stream.

    Args:
        settings: Authenticated ChirpStack connection settings.
        dev_eui: Exact device identity whose retained events should be read.
        timeout_seconds: Maximum retained-event stream duration.
        ordering: Timestamp comparison contract for the calling audit. ``datetime`` preserves
            parsed timestamp precision; ``milliseconds`` preserves whole-millisecond ordering.
        not_before: Optional inclusive lower timestamp boundary.

    Returns:
        The newest qualifying event payload, or ``None`` when the bounded stream retains no
        valid matching uplink.

    Raises:
        grpc.RpcError: If ChirpStack fails for a reason other than the expected stream
            deadline.
        ValueError: If a retained event contains an invalid timestamp or JSON payload.
    """

    latest: dict[str, Any] | None = None
    try:
        stream = ChirpStackClient(settings).stream_device_events(
            dev_eui,
            timeout=timeout_seconds,
        )
        for item in stream:
            if item.description != "up":
                continue
            event = json.loads(item.body)
            event_time = event.get("time") if isinstance(event, dict) else None
            if not isinstance(event_time, str):
                continue
            if not_before is not None and parse_rfc3339_utc(event_time) < not_before:
                continue
            if latest is None or _is_newer_timestamp(
                event_time,
                latest["time"],
                ordering=ordering,
            ):
                latest = event
    except grpc.RpcError as error:
        if error.code() != grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
    return latest


__all__ = ["latest_retained_uplink"]
