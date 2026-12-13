"""Correlate one Milesight status query with delivery and response evidence.

The live EM500 command owns fleet orchestration, and
:mod:`sensors.chirpstack.downlink_exchange` owns queue preflight, enqueueing, and stream
cleanup. This module owns the pure event-to-report transition shared by initial and
resumed captures so both paths enforce the same freshness and queue-correlation policy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sensors.chirpstack.device_event_capture import ParsedDeviceEvent as _ParsedDeviceEvent


_CALIBRATION_FIELDS = (
    "co2_calibration_config",
    "co2_abc_calibration_schedule",
    "co2_calibration_settings",
)


@dataclass
class MilesightStatusProbeCapture:
    """Apply correlated ChirpStack events to one mutable status report.

    Existing evidence is indexed during initialization, which lets a resumed capture append
    only new delivery and uplink events while preserving the original queue identity.

    Attributes:
        queue_item_id: Enqueued item whose delivery events belong to this capture.
        capture_started_at: UTC boundary used to reject retained pre-query uplinks.
        response_f_port: Application port expected for the status response.
        report: Mutable, secret-free status report receiving correlated evidence.
    """

    queue_item_id: str
    capture_started_at: datetime
    response_f_port: int
    report: dict[str, Any]
    _acknowledged: bool = field(init=False)
    _gateway_transmitted: bool = field(init=False)
    _response_observed: bool = field(init=False)
    _delivery_keys: set[tuple[Any, Any]] = field(init=False)
    _uplink_times: set[Any] = field(init=False)

    def __post_init__(self) -> None:
        """Restore correlation state and indexes from the mutable report.

        Raises:
            ValueError: If required evidence collections have the wrong shape.
        """

        delivery_events = self.report.get("delivery_events")
        status_uplinks = self.report.get("status_uplinks")
        decoded_status = self.report.get("decoded_status")
        if not isinstance(delivery_events, list):
            raise ValueError("Status report delivery_events is not a list")
        if not isinstance(status_uplinks, list):
            raise ValueError("Status report status_uplinks is not a list")
        if not isinstance(decoded_status, dict):
            raise ValueError("Status report decoded_status is not an object")
        self._acknowledged = self.report.get("confirmed_acknowledged") is True
        self._gateway_transmitted = self.report.get("gateway_transmitted") is True
        self._response_observed = self.report.get("response_observed") is True
        self._delivery_keys = {
            (item.get("description"), item.get("time"))
            for item in delivery_events
            if isinstance(item, dict)
        }
        self._uplink_times = {
            item.get("time") for item in status_uplinks if isinstance(item, dict)
        }
        self.finalize()

    @property
    def finished(self) -> bool:
        """Return whether the capture has a device response and correlated acknowledgement."""

        return self._acknowledged and self._response_observed

    def consume(self, event: object) -> bool:
        """Consume one streamed event and report whether the capture can stop.

        Args:
            event: ChirpStack stream event with ``description`` and JSON ``body`` fields.

        Returns:
            ``True`` after both the status response and its confirmed acknowledgement arrive.

        Raises:
            ValueError: If a consumed event has invalid JSON or application payload data.
        """

        parsed = _ParsedDeviceEvent.from_stream(event)  # type: ignore[arg-type]
        delivery = parsed.correlated_delivery(self.queue_item_id)
        if delivery is not None:
            self._consume_delivery(parsed, delivery)
        elif self._is_correlated_uplink(parsed):
            self._consume_uplink(parsed)
        self.finalize()
        return self.finished

    def mark_deadline_exceeded(self) -> None:
        """Record a bounded stream timeout unless the required evidence is already complete."""

        if not self.finished:
            self.report["status"] = "deadline-exceeded"
        self.finalize()

    def finalize(self) -> None:
        """Synchronize derived booleans and terminal status into the report."""

        calibration_reported = any(
            field_name in self.report["decoded_status"] for field_name in _CALIBRATION_FIELDS
        )
        self.report["confirmed_acknowledged"] = self._acknowledged
        self.report["gateway_transmitted"] = self._gateway_transmitted
        self.report["response_observed"] = self._response_observed
        self.report["calibration_state_reported"] = calibration_reported
        if self.finished:
            self.report["status"] = (
                "reported-with-calibration-state"
                if calibration_reported
                else "reported-without-calibration-state"
            )

    def _consume_delivery(
        self,
        event: _ParsedDeviceEvent,
        evidence: dict[str, Any],
    ) -> None:
        """Append new delivery evidence and update acknowledgement state.

        Args:
            event: Parsed ``ack`` or ``txack`` event for this query.
            evidence: Redacted evidence already correlated to the queue item.
        """

        key = (evidence["description"], evidence["time"])
        if key not in self._delivery_keys:
            self.report["delivery_events"].append(evidence)
            self._delivery_keys.add(key)
        if event.description == "txack":
            self._gateway_transmitted = True
        elif event.body.get("acknowledged") is True:
            self._acknowledged = True

    def _is_correlated_uplink(self, event: _ParsedDeviceEvent) -> bool:
        """Return whether an uplink belongs to this status exchange.

        Args:
            event: Parsed device event to test against the status-query boundary.

        Returns:
            ``True`` for a fresh uplink on the expected port after gateway transmission.
        """

        return (
            event.description == "up"
            and self._gateway_transmitted
            and event.body.get("fPort") == self.response_f_port
            and event.is_fresh_since(self.capture_started_at)
        )

    def _consume_uplink(self, event: _ParsedDeviceEvent) -> None:
        """Append one new status uplink and merge its decoded status object.

        Args:
            event: Fresh, post-transmission status uplink on the expected port.

        Raises:
            ValueError: If the application payload is not valid base64.
        """

        raw = event.raw_payload()
        decoded = event.body.get("object")
        decoded_status = decoded if isinstance(decoded, dict) else {}
        event_time = event.body.get("time")
        if event_time not in self._uplink_times:
            self.report["status_uplinks"].append(
                {
                    "time": event_time,
                    "f_cnt": event.body.get("fCnt"),
                    "f_port": event.body.get("fPort"),
                    "adr": event.body.get("adr"),
                    "dr": event.body.get("dr"),
                    "data": raw.hex(),
                    "object": decoded_status,
                }
            )
            self._uplink_times.add(event_time)
        self.report["decoded_status"].update(decoded_status)
        self._response_observed = True


__all__ = ["MilesightStatusProbeCapture"]
