"""Run the bounded ChirpStack stream lifecycle for EM500 status captures.

New queries and retained-report resumes share this owner for event consumption, deadline
handling, stream cleanup, state-machine finalization, and final queue evidence. Pure event
correlation remains in :mod:`dashboard.chirpstack.milesight_status_probe_capture`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient
from dashboard.chirpstack.milesight_status_probe_capture import MilesightStatusProbeCapture


STATUS_RESPONSE_F_PORT = 85


def utc_now() -> str:
    """Return the current UTC time in the durable report format.

    Returns:
        ISO-8601 UTC timestamp with a ``Z`` suffix.
    """

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def capture_status_stream(
    *,
    client: ChirpStackClient,
    events: object,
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
    try:
        for event in events:  # type: ignore[union-attr]
            if capture.consume(event):
                break
    except grpc.RpcError as error:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
        capture.mark_deadline_exceeded()
    finally:
        events.cancel()  # type: ignore[union-attr]
    capture.finalize()
    report["queue_items_after_capture"] = client.queue_count(str(report["dev_eui"]))
    report["completed_at"] = utc_now()
    return report


__all__ = ["STATUS_RESPONSE_F_PORT", "capture_status_stream", "utc_now"]
