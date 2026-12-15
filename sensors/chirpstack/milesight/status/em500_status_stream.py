"""Run the bounded ChirpStack stream lifecycle for EM500 status captures.

New queries and retained-report resumes share this owner for deadline handling,
state-machine finalization, and final queue evidence.
:mod:`sensors.chirpstack.downlink_exchange` feeds the events and cancels the stream. Pure
event correlation remains in :mod:`sensors.chirpstack.milesight.status.status_probe_capture`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import grpc

from sensors.chirpstack.client import ChirpStackClient, DeviceEventStream
from sensors.chirpstack.downlink_exchange import consume_device_events
from sensors.chirpstack.milesight.status.status_probe_capture import (
    MilesightStatusProbeCapture,
)
from common.values.time_helpers import utc_now_iso


STATUS_RESPONSE_F_PORT = 85


def capture_status_stream(
    *,
    client: ChirpStackClient,
    events: DeviceEventStream,
    report: dict[str, Any],
    capture_started_at: datetime,
) -> dict[str, Any]:
    """Consume one bounded event stream through the canonical status state machine.

    Args:
        client: Authenticated client used for the final queue check.
        events: Open ChirpStack device-event stream, cancelled before returning.
        report: Initial or resumed mutable status report.
        capture_started_at: Original query boundary used for freshness checks.

    Returns:
        The supplied report with correlated evidence and terminal state.

    Raises:
        grpc.RpcError: If ChirpStack fails outside the expected stream deadline.
        ValueError: If retained report or event data does not satisfy the capture contract.
    """

    report["status"] = "waiting"
    capture = MilesightStatusProbeCapture(
        queue_item_id=str(report["queue_item_id"]),
        capture_started_at=capture_started_at,
        response_f_port=STATUS_RESPONSE_F_PORT,
        report=report,
    )
    error = consume_device_events(events, capture.consume)
    if error is not None:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise error
        capture.mark_deadline_exceeded()
    capture.finalize()
    report["queue_items_after_capture"] = client.queue_count(str(report["dev_eui"]))
    report["completed_at"] = utc_now_iso()
    return report


__all__ = ["STATUS_RESPONSE_F_PORT", "capture_status_stream"]
