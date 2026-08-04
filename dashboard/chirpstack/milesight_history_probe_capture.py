"""Correlate ChirpStack delivery and uplink events for one Milesight history query.

The guarded live probe owns queue mutation and stream cleanup. This module owns the pure
event-to-report state transition so retained events, confirmed delivery, and terminal device
responses follow one explicit correlation policy.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Protocol

from dashboard.chirpstack.history_recovery import MilesightFamily, decode_milesight_history


class _ChirpStackDeviceEvent(Protocol):
    """Describe the event fields emitted by ChirpStack's device stream."""

    description: str
    body: str


def _captured_uplink(body: dict[str, Any], raw: bytes) -> dict[str, Any]:
    """Return the secret-free uplink fields needed for later reconciliation."""

    return {
        "time": body.get("time"),
        "f_cnt": body.get("fCnt"),
        "f_port": body.get("fPort"),
        "data": raw.hex(),
        "object": body.get("object"),
    }


def _captured_delivery_event(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return redacted confirmed-downlink or gateway-transmission evidence."""

    return {
        "description": description,
        "time": body.get("time"),
        "queue_item_id": body.get("queueItemId"),
        "acknowledged": body.get("acknowledged"),
        "f_cnt_down": body.get("fCntDown"),
        "gateway_id": body.get("gatewayId"),
    }


def _precedes_capture(body: dict[str, Any], capture_started_at: datetime) -> bool:
    """Return whether a retained uplink was emitted before this probe began."""

    value = body.get("time")
    if not isinstance(value, str):
        return False
    try:
        emitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return emitted_at.astimezone(timezone.utc) < capture_started_at


@dataclass
class MilesightHistoryProbeCapture:
    """Apply correlated device-stream events to one live probe report.

    Attributes:
        family: Milesight payload family used to decode history records.
        response_type: Command byte expected after the ``0xFC`` response prefix.
        expected_records: Record count that makes a history response terminal.
        queue_item_id: Enqueued item whose delivery events belong to this probe.
        capture_started_at: UTC boundary used to reject retained pre-probe uplinks.
        confirmed: Whether a terminal response must also have a device acknowledgement.
        report: Mutable probe report that receives redacted event evidence.
    """

    family: MilesightFamily
    response_type: int
    expected_records: int
    queue_item_id: str
    capture_started_at: datetime
    confirmed: bool
    report: dict[str, Any]
    terminal_response: bool = False

    @property
    def finished(self) -> bool:
        """Return whether the stream has all response and delivery evidence it requires."""

        return self.terminal_response and (
            not self.confirmed or self.report["confirmed_acknowledged"] is True
        )

    def consume(self, event: _ChirpStackDeviceEvent) -> bool:
        """Consume one stream event and report whether capture can stop.

        Args:
            event: ChirpStack device event containing a description and JSON body.

        Returns:
            ``True`` after a terminal device response and, for confirmed probes, its
            correlated device acknowledgement have both arrived.
        """

        body = json.loads(event.body)
        if event.description in {"ack", "txack"}:
            self._consume_delivery(event.description, body)
            return self.finished
        if event.description != "up" or _precedes_capture(body, self.capture_started_at):
            return False
        raw = base64.b64decode(body.get("data", ""))
        command_prefix = bytes((0xFC, self.response_type))
        if not (raw.startswith(command_prefix) or raw.startswith(b"\x20\xce")):
            return False
        self.report["uplinks"].append(_captured_uplink(body, raw))
        self._consume_application_response(raw, command_prefix)
        return self.finished

    def _consume_delivery(self, description: str, body: dict[str, Any]) -> None:
        """Retain only delivery evidence correlated to the enqueued query."""

        captured = _captured_delivery_event(description, body)
        if captured["queue_item_id"] != self.queue_item_id:
            return
        self.report["delivery_events"].append(captured)
        if description == "ack":
            self.report["confirmed_acknowledged"] = body.get("acknowledged") is True

    def _consume_application_response(self, raw: bytes, command_prefix: bytes) -> None:
        """Decode one matching response and update its terminal state."""

        if raw.startswith(b"\x20\xce"):
            records = decode_milesight_history(self.family, raw)
            self.report["decoded_records"].extend(
                {"ts": record.timestamp_ms, "values": record.values} for record in records
            )
            self.report["stream_status"] = "history-received"
            self.terminal_response = (
                len(self.report["decoded_records"]) >= self.expected_records
            )
            return
        if raw == command_prefix + b"\x00":
            self.report["stream_status"] = "query-accepted"
            return
        if raw in {command_prefix + b"\x01", command_prefix + b"\x02"}:
            self.report["stream_status"] = "invalid-time" if raw[-1] == 1 else "no-data"
            self.terminal_response = True


__all__ = ["MilesightHistoryProbeCapture"]
