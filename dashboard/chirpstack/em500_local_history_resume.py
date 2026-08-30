"""Resume pending EM500-CO2 local-history captures without new queue mutation.

This owner reconnects retained ChirpStack queue identities to the shared history-capture
state machine. Fleet verification and CLI dispatch remain in
:mod:`dashboard.chirpstack.verify_em500_local_history`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import grpc

from dashboard.chirpstack import em500_local_history_comparison as history_comparison
from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings
from dashboard.chirpstack.concurrent_targets import collect_target_results
from dashboard.chirpstack.history_recovery import MilesightFamily
from dashboard.chirpstack.milesight_history_probe_capture import (
    MilesightHistoryProbeCapture,
)
from scripts.json_helpers import clone_json_object
from scripts.time_helpers import utc_now_iso


def resume_target_history(
    *,
    settings: ChirpStackSettings,
    result: dict[str, Any],
    capture_started_at: datetime,
    capture_timeout: float,
) -> dict[str, Any]:
    """Resume one queued history capture without enqueueing another request.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        result: Retained per-device report with the original queue item identity.
        capture_started_at: Original fleet capture boundary for freshness checks.
        capture_timeout: Maximum resumed stream duration in seconds.

    Returns:
        Deep-copied result with newly captured evidence and refreshed verification state.

    Raises:
        grpc.RpcError: If ChirpStack cannot open or finalize the resumed capture.
        KeyError: If the retained report is missing required probe state.
        ValueError: If a captured event violates the history response contract.
    """

    resumed = clone_json_object(result)
    probe = resumed["probe"]
    client = ChirpStackClient(settings)
    events = client.stream_device_events(resumed["dev_eui"], timeout=capture_timeout)
    capture = MilesightHistoryProbeCapture(
        family=MilesightFamily.EM500_CO2,
        response_type=0x6C,
        expected_records=len(resumed["expected_thingsboard_observations"]),
        queue_item_id=probe["queue_item_id"],
        capture_started_at=capture_started_at,
        confirmed=True,
        report=probe,
    )
    try:
        for event in events:  # type: ignore[union-attr]
            if capture.consume(event):
                break
    except grpc.RpcError as error:
        if probe["stream_status"] != "history-received":
            probe["stream_status"] = error.code().name.lower()
    finally:
        events.cancel()  # type: ignore[union-attr]
    probe["queue_items_after_capture"] = client.queue_count(resumed["dev_eui"])
    return history_comparison.finalize_history_result(resumed)


def resume_fleet_history(
    *,
    settings: ChirpStackSettings,
    report: dict[str, Any],
    capture_timeout: float,
) -> dict[str, Any]:
    """Finish pending fleet captures while preserving their queue identities.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        report: Retained fleet report to finalize in place.
        capture_timeout: Maximum resumed stream duration per pending device.

    Returns:
        The supplied report with sorted finalized results and completion metadata.

    Raises:
        ValueError: If the retained report lacks a results list or capture timestamp.
    """

    results = report.get("results")
    if not isinstance(results, list):
        raise ValueError("History-verification report is missing its results list")
    capture_started_at = datetime.fromisoformat(
        str(report["recorded_at"]).replace("Z", "+00:00")
    )
    finalized = [history_comparison.finalize_history_result(item) for item in results]
    pending = [
        item
        for item in finalized
        if item["verified"] is not True and isinstance(item.get("probe"), dict)
    ]

    def resume_target(item: dict[str, Any]) -> dict[str, Any]:
        """Resume one pending result without changing its queue identity."""

        return resume_target_history(
            settings=settings,
            result=item,
            capture_started_at=capture_started_at,
            capture_timeout=capture_timeout,
        )

    def failed_target(item: dict[str, Any], error: Exception) -> dict[str, Any]:
        """Preserve one pending result with its handled resume failure."""

        failed = clone_json_object(item)
        failed["resume_error"] = f"{type(error).__name__}: {error}"
        return failed

    resumed = collect_target_results(pending, resume_target, failed_target)
    replacements = {item["name"]: item for item in resumed}
    report["results"] = sorted(
        [replacements.get(item["name"], item) for item in finalized],
        key=lambda item: item["name"],
    )
    report["verified_targets"] = sum(item["verified"] is True for item in report["results"])
    report["completed_at"] = utc_now_iso()
    return report


__all__ = ["resume_fleet_history", "resume_target_history"]
