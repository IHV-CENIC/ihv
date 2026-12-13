"""Resume retained EM500 status reports without enqueueing new downlinks.

This module owns status-exchange completion policy, detached per-device resume, pending-result
selection, and fleet report finalization. New-query mutation and CLI dispatch remain in
:mod:`sensors.chirpstack.milesight.probe_em500_status`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import grpc

from sensors.chirpstack.milesight import em500_status_stream as status_stream
from sensors.chirpstack.client import ChirpStackClient, ChirpStackSettings
from common.io.json_helpers import clone_json_object
from common.values.time_helpers import utc_now_iso


_COMPLETED_STATUSES = frozenset(
    {"reported-with-calibration-state", "reported-without-calibration-state"}
)


def resume_device_status(
    *,
    settings: ChirpStackSettings,
    pending: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Resume one pending status capture without enqueueing another downlink.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        pending: Retained per-device report containing the original queue identity.
        capture_timeout: Maximum event-stream duration in seconds.

    Returns:
        Detached report with old and newly correlated evidence merged once.

    Raises:
        KeyError: If the retained report lacks its capture boundary, device, or queue ID.
        ValueError: If retained report or event data does not satisfy the capture contract.
        grpc.RpcError: If ChirpStack fails outside the expected stream deadline.
    """

    client = ChirpStackClient(settings)
    report = clone_json_object(pending)
    started_at = datetime.fromisoformat(
        str(report["capture_started_at"]).replace("Z", "+00:00")
    )
    events = client.stream_device_events(str(report["dev_eui"]), timeout=capture_timeout)
    return status_stream.capture_status_stream(
        client=client,
        events=events,
        report=report,
        capture_started_at=started_at,
    )


def status_exchange_complete(result: dict[str, Any]) -> bool:
    """Return whether one result proves a terminal response, ACK, and empty queue.

    Args:
        result: Per-device status result from an initial or resumed capture.

    Returns:
        ``True`` only when every completion invariant is present.
    """

    return (
        result.get("status") in _COMPLETED_STATUSES
        and result.get("confirmed_acknowledged") is True
        and result.get("response_observed") is True
        and result.get("queue_items_after_capture") == 0
    )


def completed_target_count(results: list[dict[str, Any]]) -> int:
    """Count fully correlated status exchanges in one fleet report.

    Args:
        results: Per-device status results from one fleet report.

    Returns:
        Number of results satisfying every completion invariant.
    """

    return sum(status_exchange_complete(item) for item in results)


def resume_fleet_status(
    *,
    settings: ChirpStackSettings,
    report: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Finish pending fleet results while preserving original queue identities.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        report: Mutable fleet report containing retained per-device results.
        capture_timeout: Per-device event-stream duration in seconds.

    Returns:
        The supplied report with pending results replaced and completion recounted.

    Raises:
        ValueError: If the fleet report does not contain a results list.
    """

    results = report.get("results")
    if not isinstance(results, list):
        raise ValueError("Status report is missing its results list")
    pending = [
        item
        for item in results
        if isinstance(item, dict) and not status_exchange_complete(item)
    ]
    pending.sort(key=lambda item: str(item.get("name", "")), reverse=True)
    replacements: dict[str, dict[str, Any]] = {}
    for item in pending:
        try:
            replacements[str(item["name"])] = resume_device_status(
                settings=settings,
                pending=item,
                capture_timeout=capture_timeout,
            )
        except (grpc.RpcError, OSError, ValueError) as error:
            failed = clone_json_object(item)
            failed["status"] = "resume-error"
            failed["resume_error"] = f"{type(error).__name__}: {error}"
            replacements[str(item["name"])] = failed
    report["results"] = sorted(
        [replacements.get(str(item.get("name")), item) for item in results],
        key=lambda item: item["name"],
    )
    report["completed_targets"] = completed_target_count(report["results"])
    report["completed_at"] = utc_now_iso()
    return report


__all__ = [
    "completed_target_count",
    "resume_device_status",
    "resume_fleet_status",
    "status_exchange_complete",
]
