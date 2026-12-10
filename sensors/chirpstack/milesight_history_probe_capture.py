"""Correlate ChirpStack delivery and uplink events for one Milesight history query.

The guarded live probe starts each query through
:mod:`sensors.chirpstack.downlink_exchange`, which owns queue preflight, enqueueing, stream
consumption, and cleanup. This module
owns history-specific event-to-report transitions while
:mod:`sensors.chirpstack.device_event_capture` provides the shared parsing, freshness,
payload, and queue-correlation boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sensors.chirpstack.client import DeviceEventStream
from sensors.chirpstack.device_event_capture import ParsedDeviceEvent as _ParsedDeviceEvent
from sensors.chirpstack.downlink_exchange import consume_device_events
from sensors.chirpstack.history_recovery import MilesightFamily, decode_milesight_history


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

    def consume_stream(self, events: DeviceEventStream) -> None:
        """Consume a bounded stream until the probe finishes, and always cancel it.

        A stream error before the history arrives sets ``stream_status`` to the lowercase
        gRPC status name, such as ``deadline_exceeded``. After the history arrives, the
        error changes nothing.

        Args:
            events: Open device event stream for the probed device.
        """

        error = consume_device_events(events, self.consume)
        if error is not None and self.report["stream_status"] != "history-received":
            self.report["stream_status"] = error.code().name.lower()

    def consume(self, event: object) -> bool:
        """Consume one stream event and report whether capture can stop.

        Args:
            event: ChirpStack device event containing a description and JSON body.

        Returns:
            ``True`` after a terminal device response and, for confirmed probes, its
            correlated device acknowledgement have both arrived.

        Raises:
            ValueError: If the event body or application payload is invalid.
        """

        parsed = _ParsedDeviceEvent.from_stream(event)  # type: ignore[arg-type]
        delivery = parsed.correlated_delivery(self.queue_item_id)
        if delivery is not None:
            self._consume_delivery(parsed, delivery)
            return self.finished
        if parsed.description != "up" or not parsed.is_fresh_since(self.capture_started_at):
            return False
        raw = parsed.raw_payload()
        command_prefix = bytes((0xFC, self.response_type))
        if not (raw.startswith(command_prefix) or raw.startswith(b"\x20\xce")):
            return False
        self.report["uplinks"].append(
            {
                "time": parsed.body.get("time"),
                "f_cnt": parsed.body.get("fCnt"),
                "f_port": parsed.body.get("fPort"),
                "data": raw.hex(),
                "object": parsed.body.get("object"),
            }
        )
        self._consume_application_response(raw, command_prefix)
        return self.finished

    def _consume_delivery(
        self,
        event: _ParsedDeviceEvent,
        evidence: dict[str, Any],
    ) -> None:
        """Retain delivery evidence and update acknowledgement state.

        Args:
            event: Parsed ``ack`` or ``txack`` event for this query.
            evidence: Redacted evidence already correlated to the queue item.
        """

        self.report["delivery_events"].append(evidence)
        if event.description == "ack":
            self.report["confirmed_acknowledged"] = event.body.get("acknowledged") is True

    def _consume_application_response(self, raw: bytes, command_prefix: bytes) -> None:
        """Decode one matching response and update its terminal state.

        Args:
            raw: Decoded Milesight application payload.
            command_prefix: Expected ``0xFC`` response prefix for the query type.

        Raises:
            ValueError: If a history payload does not match the selected device family.
        """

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
