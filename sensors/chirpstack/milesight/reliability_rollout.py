"""Apply and verify device-side reliability features for the Milesight fleet.

This guarded mutation owner performs fleet queue preflight, confirmed downlink delivery,
correlated event capture, and concurrent fleet reporting. Each device downlink goes through
:mod:`sensors.chirpstack.downlink_exchange`. Fleet identity and command bytes belong to the
pure :mod:`sensors.chirpstack.milesight.reliability_policy` owner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import grpc

from sensors.chirpstack.client import (
    ChirpStackClient,
    ChirpStackSettings,
    DeviceEventStream,
)
from sensors.chirpstack.concurrent_targets import collect_target_results
from sensors.chirpstack.device_event_capture import ParsedDeviceEvent as _ParsedDeviceEvent
from sensors.chirpstack.device_management import ChirpStackDeviceManager
from sensors.chirpstack.downlink_exchange import consume_device_events, open_downlink_exchange
from sensors.chirpstack.milesight.reliability_policy import (
    FEATURE_RESPONSES,
    TARGETS,
    MilesightTarget,
    milesight_feature_downlink,
)
from common.values.time_helpers import format_aware_rfc3339, utc_now_iso


@dataclass
class _CaptureState:
    """Evidence gathered while watching one device's event stream.

    Attributes:
        delivery_events: Queue-correlated delivery records, in stream order.
        fresh_device_events: Device events first seen after the downlink was queued.
        acknowledged: Whether the device confirmed the downlink.
        feature_echo: Whether the device replied with the documented feature response.
        fresh_join: Whether the device rejoined during the capture.
    """

    delivery_events: list[dict[str, Any]] = field(default_factory=list)
    fresh_device_events: list[dict[str, Any]] = field(default_factory=list)
    acknowledged: bool = False
    feature_echo: bool = False
    fresh_join: bool = False

    @property
    def receipt_complete(self) -> bool:
        """Report whether both the acknowledgement and the feature echo arrived.

        A confirmed acknowledgement alone proves radio receipt but not that the
        device applied the setting, so the capture waits for the echo too.
        """

        return self.acknowledged and self.feature_echo


def apply_feature_to_device(
    *,
    settings: ChirpStackSettings,
    target: MilesightTarget,
    feature: str,
    capture_timeout: float,
) -> dict[str, Any]:
    """Send one confirmed setting and capture device-receipt evidence.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        target: Exact allowlisted device receiving the setting.
        feature: Supported reliability feature name.
        capture_timeout: Maximum event-stream duration in seconds.

    Returns:
        Queue-correlated delivery, response, and post-capture queue evidence.

    Raises:
        ValueError: If the device has a pending downlink before the operation.
        grpc.RpcError: If ChirpStack fails outside the expected capture timeout.
    """

    query = milesight_feature_downlink(feature)
    with open_downlink_exchange(
        ChirpStackClient(settings),
        target.dev_eui,
        query,
        confirmed=True,
        capture_timeout=capture_timeout,
        label=target.name,
    ) as exchange:
        state, status = _capture_receipt(
            exchange.events,
            queue_item_id=exchange.queue_item_id,
            feature=feature,
            started_at=exchange.started_at,
        )

    return {
        "name": target.name,
        "dev_eui": target.dev_eui,
        "family": target.family,
        "feature": feature,
        "capture_started_at": format_aware_rfc3339(exchange.started_at),
        "queue_item_id": exchange.queue_item_id,
        "f_port": query.f_port,
        "payload": query.payload.hex(),
        "confirmed": True,
        "delivery_events": state.delivery_events,
        "fresh_device_events": state.fresh_device_events,
        "status": status,
        "confirmed_acknowledged": state.acknowledged,
        "feature_echo_observed": state.feature_echo,
        "fresh_join_observed": state.fresh_join,
        "queue_items_after_capture": ChirpStackClient(settings).queue_count(target.dev_eui),
        "completed_at": utc_now_iso(),
    }


def _capture_receipt(
    events: DeviceEventStream,
    *,
    queue_item_id: str,
    feature: str,
    started_at: datetime,
) -> tuple[_CaptureState, str]:
    """Watch the event stream until the receipt is complete or the deadline passes.

    The stream is always cancelled, so a completed capture does not leave the
    subscription open against ChirpStack.

    Args:
        events: Open device-event stream.
        queue_item_id: Identifier correlating delivery events with the downlink.
        feature: Supported reliability feature name.
        started_at: Instant the capture began, used to reject stale device events.

    Returns:
        The gathered evidence and the capture status.

    Raises:
        grpc.RpcError: If ChirpStack fails for a reason other than the deadline.
    """

    state = _CaptureState()

    def consume(event: Any) -> bool:
        _record_event(
            state,
            _ParsedDeviceEvent.from_stream(event),
            queue_item_id=queue_item_id,
            feature=feature,
            started_at=started_at,
        )
        return state.receipt_complete

    error = consume_device_events(events, consume)
    if error is not None:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise error
        return state, "deadline-exceeded"
    return state, "enabled-and-acknowledged" if state.receipt_complete else "waiting"


def _record_event(
    state: _CaptureState,
    parsed: _ParsedDeviceEvent,
    *,
    queue_item_id: str,
    feature: str,
    started_at: datetime,
) -> None:
    """Add one stream event to the capture evidence.

    An event correlated with the queued downlink is delivery evidence. Any other
    join or uplink counts only when it arrived after the capture began, which keeps
    a retained earlier event from reading as a reply to this downlink.

    Args:
        state: Evidence gathered so far, updated in place.
        parsed: One parsed device event.
        queue_item_id: Identifier correlating delivery events with the downlink.
        feature: Supported reliability feature name.
        started_at: Instant the capture began.
    """

    delivery = parsed.correlated_delivery(queue_item_id)
    if delivery is not None:
        state.delivery_events.append(delivery)
        if parsed.description == "ack" and parsed.body.get("acknowledged") is True:
            state.acknowledged = True
        return
    if parsed.description not in {"join", "up"} or not parsed.is_fresh_since(started_at):
        return
    raw = parsed.raw_payload()
    state.fresh_device_events.append(_fresh_event_record(parsed, raw))
    state.fresh_join = state.fresh_join or parsed.description == "join"
    state.feature_echo = state.feature_echo or (
        parsed.description == "up" and raw == FEATURE_RESPONSES.get(feature)
    )


def _fresh_event_record(parsed: _ParsedDeviceEvent, raw: bytes) -> dict[str, Any]:
    """Project one fresh device event into its report record."""

    return {
        "description": parsed.description,
        "time": parsed.body.get("time"),
        "f_cnt": parsed.body.get("fCnt"),
        "f_port": parsed.body.get("fPort"),
        "adr": parsed.body.get("adr"),
        "dr": parsed.body.get("dr"),
        "data": raw.hex(),
    }


def apply_fleet_feature(
    *,
    settings: ChirpStackSettings,
    manager: ChirpStackDeviceManager,
    feature: str,
    apply: bool,
    capture_timeout: float,
    targets: tuple[MilesightTarget, ...] = TARGETS,
) -> dict[str, Any]:
    """Plan or apply one setting to the selected active Milesight targets.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
        manager: Direct device/profile resource owner.
        feature: Supported reliability feature name.
        apply: Whether to enqueue the setting after preflight.
        capture_timeout: Per-device event-stream duration in seconds.
        targets: Exact subset of the active allowlist to process.

    Returns:
        Dry-run target inventory or sorted per-device delivery results.

    Raises:
        ValueError: If no target is selected, a queue is non-empty, or Rejoin Mode
            targets a profile without OTAA support.
    """

    if not targets:
        raise ValueError("At least one Milesight target is required")
    query = milesight_feature_downlink(feature)
    expected_devices = {item.name: item.dev_eui for item in targets}
    inventory = manager.inventory(expected_devices)
    queues = {item.name: manager.queue_count(item.dev_eui) for item in targets}
    if any(queues.values()):
        raise ValueError("At least one Milesight target queue is not empty")
    if feature == "rejoin-mode":
        profile_ids = {inventory[item.name].device_profile_id for item in targets}
        if any(
            not manager.get_profile(profile_id).supports_otaa for profile_id in profile_ids
        ):
            raise ValueError("Rejoin Mode requires every target profile to support OTAA")
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": feature,
        "apply": apply,
        "recorded_at": utc_now_iso(),
        "target_count": len(targets),
        "f_port": query.f_port,
        "payload": query.payload.hex(),
        "confirmed": True,
        "queues_before": queues,
        "results": [],
    }
    if not apply:
        report["targets"] = [
            {"name": item.name, "dev_eui": item.dev_eui, "family": item.family}
            for item in targets
        ]
        return report

    def apply_target(target: MilesightTarget) -> dict[str, Any]:
        """Apply the selected feature to one fleet target."""

        return apply_feature_to_device(
            settings=settings,
            target=target,
            feature=feature,
            capture_timeout=capture_timeout,
        )

    def failed_target(target: MilesightTarget, error: Exception) -> dict[str, Any]:
        """Project one handled target failure into the rollout report."""

        return {
            "name": target.name,
            "dev_eui": target.dev_eui,
            "feature": feature,
            "status": "error",
            "error": f"{type(error).__name__}: {error}",
        }

    report["results"] = collect_target_results(
        targets,
        apply_target,
        failed_target,
    )
    successful = sum(
        item.get("status") == "enabled-and-acknowledged"
        and item.get("confirmed_acknowledged") is True
        and item.get("feature_echo_observed") is True
        and any(
            event.get("description") == "txack" for event in item.get("delivery_events", [])
        )
        for item in report["results"]
    )
    report["successful_targets"] = successful
    report["completed_at"] = utc_now_iso()
    return report


__all__ = ["apply_feature_to_device", "apply_fleet_feature"]
