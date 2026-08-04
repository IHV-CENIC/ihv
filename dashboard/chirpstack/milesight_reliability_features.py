"""Enable and verify device-side reliability features for the Milesight fleet.

This module owns the exact active-device allowlist, documented setting payloads,
concurrent delivery, and queue-correlated response evidence. Device-profile policy
and command-line concerns live in separate owners.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any

import grpc

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings
from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from dashboard.chirpstack.history_recovery import DownlinkQuery


@dataclass(frozen=True)
class MilesightTarget:
    """Identify one managed Milesight device and its history payload family.

    Attributes:
        name: Exact ChirpStack device display name.
        dev_eui: Canonical hexadecimal DevEUI.
        family: History-decoder family used by reconciliation reports.
    """

    name: str
    dev_eui: str
    family: str


TARGETS = (
    MilesightTarget("EM500-CO2-915M-1", "24e124126f015410", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-2", "24e124126f015418", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-3", "24e124126f211868", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-4", "24e124126f218775", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-5", "24e124126f426180", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-6", "24e124126f427032", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-7", "24e124126f427423", "em500-co2"),
    MilesightTarget("EM500-CO2-915M-8", "24e124126f427446", "em500-co2"),
    MilesightTarget("EM500-PP-4842", "24e124126e471477", "em500-pp"),
)
FEATURE_COMMANDS = {
    "data-storage": bytes.fromhex("ff6801"),
    "data-retransmission": bytes.fromhex("ff6901"),
    "rejoin-mode": bytes.fromhex("7e05090050da01017e"),
}
FEATURE_RESPONSES = {
    "data-storage": bytes.fromhex("fe6801"),
    "data-retransmission": bytes.fromhex("fe6901"),
    "rejoin-mode": bytes.fromhex("7e850600007e"),
}


def _utc_now() -> str:
    """Return the current UTC time in the report timestamp format."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _event_is_fresh(body: dict[str, Any], started_at: datetime) -> bool:
    """Return whether an event body was emitted after an operation began.

    Args:
        body: Parsed ChirpStack event body.
        started_at: Inclusive UTC operation boundary.

    Returns:
        ``True`` when the event has a valid timestamp at or after the boundary.
    """

    value = body.get("time")
    if not isinstance(value, str):
        return False
    try:
        emitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return emitted_at.astimezone(timezone.utc) >= started_at


def milesight_feature_downlink(feature: str) -> DownlinkQuery:
    """Build one documented Milesight enable command for default FPort 85.

    Args:
        feature: Supported reliability feature name.

    Returns:
        Confirmable downlink payload with no history-record expectation.

    Raises:
        ValueError: If the feature is not in the documented command allowlist.
    """

    try:
        payload = FEATURE_COMMANDS[feature]
    except KeyError as error:
        raise ValueError(f"Unsupported Milesight reliability feature: {feature}") from error
    return DownlinkQuery(f_port=85, payload=payload, maximum_records=0)


def _captured_delivery(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return redacted fields that correlate a queued downlink.

    Args:
        description: ChirpStack delivery-event kind.
        body: Parsed delivery-event body.

    Returns:
        Non-secret delivery fields suitable for a durable report.
    """

    return {
        "description": description,
        "time": body.get("time"),
        "queue_item_id": body.get("queueItemId"),
        "acknowledged": body.get("acknowledged"),
        "f_cnt_down": body.get("fCntDown"),
        "gateway_id": body.get("gatewayId"),
    }


def _captured_fresh_event(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return non-secret join or uplink evidence emitted after a command.

    Args:
        description: ChirpStack device-event kind.
        body: Parsed device-event body.

    Returns:
        Timing, radio, and hexadecimal payload evidence without credentials.
    """

    return {
        "description": description,
        "time": body.get("time"),
        "f_cnt": body.get("fCnt"),
        "f_port": body.get("fPort"),
        "adr": body.get("adr"),
        "dr": body.get("dr"),
        "data": base64.b64decode(body.get("data", "")).hex(),
    }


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
            body = json.loads(event.body)
            if event.description in {"ack", "txack"}:
                captured = _captured_delivery(event.description, body)
                if captured["queue_item_id"] != queue_item_id:
                    continue
                report["delivery_events"].append(captured)
                if event.description == "ack" and body.get("acknowledged") is True:
                    acknowledged = True
            elif event.description in {"join", "up"} and _event_is_fresh(body, started_at):
                captured = _captured_fresh_event(event.description, body)
                report["fresh_device_events"].append(captured)
                fresh_join = fresh_join or event.description == "join"
                feature_echo = feature_echo or (
                    event.description == "up"
                    and bytes.fromhex(captured["data"]) == FEATURE_RESPONSES.get(feature)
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


__all__ = [
    "FEATURE_COMMANDS",
    "FEATURE_RESPONSES",
    "TARGETS",
    "MilesightTarget",
    "apply_feature_to_device",
    "apply_fleet_feature",
    "milesight_feature_downlink",
]
