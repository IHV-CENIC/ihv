"""Apply and verify device-side reliability features for the Milesight fleet.

This guarded mutation owner performs queue preflight, confirmed downlink delivery, correlated
event capture, and concurrent fleet reporting. Fleet identity and command bytes belong to the
pure :mod:`dashboard.chirpstack.milesight_reliability_policy` owner.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings
from dashboard.chirpstack.device_event_capture import ParsedDeviceEvent as _ParsedDeviceEvent
from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from dashboard.chirpstack.milesight_reliability_policy import (
    FEATURE_RESPONSES,
    TARGETS,
    MilesightTarget,
    milesight_feature_downlink,
)


def _utc_now() -> str:
    """Return the current UTC time in the report timestamp format."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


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

    client = ChirpStackClient(settings)
    queue_before = client.queue_count(target.dev_eui)
    if queue_before:
        raise ValueError(f"{target.name} queue is not empty: {queue_before}")
    events = client.stream_device_events(target.dev_eui, timeout=capture_timeout)
    started_at = datetime.now(timezone.utc)
    query = milesight_feature_downlink(feature)
    queue_item_id = client.enqueue(target.dev_eui, query, confirmed=True)
    report: dict[str, Any] = {
        "name": target.name,
        "dev_eui": target.dev_eui,
        "family": target.family,
        "feature": feature,
        "capture_started_at": started_at.isoformat().replace("+00:00", "Z"),
        "queue_item_id": queue_item_id,
        "f_port": query.f_port,
        "payload": query.payload.hex(),
        "confirmed": True,
        "delivery_events": [],
        "fresh_device_events": [],
        "status": "waiting",
    }
    acknowledged = False
    fresh_join = False
    feature_echo = False
    try:
        for event in events:  # type: ignore[union-attr]
            parsed = _ParsedDeviceEvent.from_stream(event)
            delivery = parsed.correlated_delivery(queue_item_id)
            if delivery is not None:
                report["delivery_events"].append(delivery)
                if parsed.description == "ack" and parsed.body.get("acknowledged") is True:
                    acknowledged = True
            elif parsed.description in {"join", "up"} and parsed.is_fresh_since(started_at):
                raw = parsed.raw_payload()
                captured = {
                    "description": parsed.description,
                    "time": parsed.body.get("time"),
                    "f_cnt": parsed.body.get("fCnt"),
                    "f_port": parsed.body.get("fPort"),
                    "adr": parsed.body.get("adr"),
                    "dr": parsed.body.get("dr"),
                    "data": raw.hex(),
                }
                report["fresh_device_events"].append(captured)
                fresh_join = fresh_join or parsed.description == "join"
                feature_echo = feature_echo or (
                    parsed.description == "up" and raw == FEATURE_RESPONSES.get(feature)
                )
            if acknowledged and feature_echo:
                report["status"] = "enabled-and-acknowledged"
                break
    except grpc.RpcError as error:
        if error.code() is not grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
        report["status"] = "deadline-exceeded"
    finally:
        events.cancel()  # type: ignore[union-attr]
    report["confirmed_acknowledged"] = acknowledged
    report["feature_echo_observed"] = feature_echo
    report["fresh_join_observed"] = fresh_join
    report["queue_items_after_capture"] = ChirpStackClient(settings).queue_count(
        target.dev_eui
    )
    report["completed_at"] = _utc_now()
    return report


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
        "recorded_at": _utc_now(),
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
    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        futures = {
            executor.submit(
                apply_feature_to_device,
                settings=settings,
                target=target,
                feature=feature,
                capture_timeout=capture_timeout,
            ): target
            for target in targets
        }
        for future in as_completed(futures):
            target = futures[future]
            try:
                report["results"].append(future.result())
            except (grpc.RpcError, OSError, ValueError) as error:
                report["results"].append(
                    {
                        "name": target.name,
                        "dev_eui": target.dev_eui,
                        "feature": feature,
                        "status": "error",
                        "error": f"{type(error).__name__}: {error}",
                    }
                )
    report["results"].sort(key=lambda item: item["name"])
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
    report["completed_at"] = _utc_now()
    return report


__all__ = ["apply_feature_to_device", "apply_fleet_feature"]
