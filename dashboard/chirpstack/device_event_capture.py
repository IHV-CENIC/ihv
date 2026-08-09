"""Parse ChirpStack device-stream events into safe reusable evidence.

Live commands own stream creation, cancellation, and queue mutation. This module owns the
shared, pure boundary for parsing event JSON, rejecting stale device events, decoding payloads,
and correlating delivery evidence to the exact queued downlink.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Protocol


class _StreamedDeviceEvent(Protocol):
    """Describe the fields emitted by ChirpStack's device event stream."""

    description: str
    body: str


@dataclass(frozen=True)
class ParsedDeviceEvent:
    """Represent one parsed ChirpStack event without retaining credentials.

    Attributes:
        description: ChirpStack event kind such as ``ack``, ``txack``, ``join``, or ``up``.
        body: Parsed JSON object supplied by the device event stream.
    """

    description: str
    body: dict[str, Any]

    @classmethod
    def from_stream(cls, event: _StreamedDeviceEvent) -> ParsedDeviceEvent:
        """Parse one streamed event and require an object-shaped body.

        Args:
            event: ChirpStack event containing a description and JSON body.

        Returns:
            Parsed event ready for freshness and correlation checks.

        Raises:
            ValueError: If the event body is invalid JSON or is not an object.
        """

        body = json.loads(event.body)
        if not isinstance(body, dict):
            raise ValueError("ChirpStack device event body is not an object")
        return cls(description=event.description, body=body)

    def is_fresh_since(self, started_at: datetime) -> bool:
        """Return whether the event has a valid timestamp at or after a capture boundary.

        Args:
            started_at: Timezone-aware lower bound for accepted device events.

        Returns:
            ``True`` only for a parseable, timezone-aware event timestamp on or after the
            supplied boundary. Missing, malformed, or timezone-naive values fail closed.
        """

        value = self.body.get("time")
        if not isinstance(value, str):
            return False
        try:
            emitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return False
        if emitted_at.tzinfo is None:
            return False
        return emitted_at.astimezone(timezone.utc) >= started_at.astimezone(timezone.utc)

    def raw_payload(self) -> bytes:
        """Decode the event's base64 application payload.

        Returns:
            Raw payload bytes, or empty bytes when ChirpStack omitted the field.

        Raises:
            ValueError: If the payload field is not text or is not valid base64.
        """

        value = self.body.get("data", "")
        if not isinstance(value, str):
            raise ValueError("ChirpStack device event data is not text")
        try:
            return base64.b64decode(value, validate=True)
        except ValueError as error:
            raise ValueError("ChirpStack device event data is not valid base64") from error

    def correlated_delivery(self, queue_item_id: str) -> dict[str, Any] | None:
        """Return redacted delivery evidence for the selected queue item.

        Args:
            queue_item_id: Exact queued downlink identifier owned by the capture.

        Returns:
            Secret-free delivery evidence for a matching ``ack`` or ``txack`` event, or
            ``None`` when the event is unrelated.
        """

        if self.description not in {"ack", "txack"}:
            return None
        if self.body.get("queueItemId") != queue_item_id:
            return None
        return {
            "description": self.description,
            "time": self.body.get("time"),
            "queue_item_id": self.body.get("queueItemId"),
            "acknowledged": self.body.get("acknowledged"),
            "f_cnt_down": self.body.get("fCntDown"),
            "gateway_id": self.body.get("gatewayId"),
        }


__all__ = ["ParsedDeviceEvent"]
