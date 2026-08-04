#!/usr/bin/env python3
"""Apply guarded ChirpStack and device-side Milesight reliability settings."""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import grpc
from chirpstack_api.api import application_pb2, application_pb2_grpc
from chirpstack_api.api import device_pb2, device_pb2_grpc
from chirpstack_api.api import device_profile_pb2, device_profile_pb2_grpc
from google.protobuf import empty_pb2

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.history_recovery import DownlinkQuery
from scripts.json_helpers import write_json


@dataclass(frozen=True)
class MilesightTarget:
    """Identify one active device and its history payload family."""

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
PILOT_TARGET = next(item for item in TARGETS if item.name.endswith("-5"))
PILOT_CANDIDATES = tuple(item for item in TARGETS if item.name.endswith(("-5", "-6", "-8")))
PILOT_PROFILE_NAME = "EM500-CO2 - DR0-DR2 ADR pilot"
PILOT_PROFILE_DESCRIPTION = (
    "EM500-CO2 default ADR clone capped at US915 DR2 for the unit 5 RF pilot."
)
PILOT_ADR_ALGORITHM_ID = "default_dr2_cap"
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
    """Return a stable UTC timestamp for durable reports."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _event_is_fresh(body: dict[str, Any], started_at: datetime) -> bool:
    """Return whether an event body was emitted after the operation started."""

    value = body.get("time")
    if not isinstance(value, str):
        return False
    try:
        emitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return emitted_at.astimezone(timezone.utc) >= started_at


def milesight_feature_downlink(feature: str) -> DownlinkQuery:
    """Build one documented Milesight enable command for default FPort 85."""

    try:
        payload = FEATURE_COMMANDS[feature]
    except KeyError as error:
        raise ValueError(f"Unsupported Milesight reliability feature: {feature}") from error
    return DownlinkQuery(f_port=85, payload=payload, maximum_records=0)


class MilesightReliabilityManager:
    """Own live fleet discovery and the isolated device-profile pilot mutation."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        self.settings = settings
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)
        self.devices = device_pb2_grpc.DeviceServiceStub(self.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.channel)

    def inventory(self) -> dict[str, device_pb2.Device]:
        """Return exact configured devices after validating names and DevEUIs."""

        expected = {item.name: item for item in TARGETS}
        found: dict[str, device_pb2.Device] = {}
        applications = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        for application in applications.result:
            devices = self.devices.List(
                device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            for item in devices.result:
                target = expected.get(item.name)
                if target is None:
                    continue
                if item.dev_eui != target.dev_eui:
                    raise ValueError(f"DevEUI mismatch for {item.name}")
                found[item.name] = self.devices.Get(
                    device_pb2.GetDeviceRequest(dev_eui=item.dev_eui),
                    metadata=self.settings.metadata,
                    timeout=20,
                ).device
        missing = sorted(set(expected) - set(found))
        if missing:
            raise ValueError(f"Missing Milesight targets: {', '.join(missing)}")
        return found

    def queue_count(self, dev_eui: str) -> int:
        """Return the current application-downlink queue size."""

        return self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(dev_eui=dev_eui, count_only=True),
            metadata=self.settings.metadata,
            timeout=20,
        ).total_count

    def get_profile(self, profile_id: str) -> device_profile_pb2.DeviceProfile:
        """Return one complete device profile."""

        return self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=profile_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_profile

    def named_profiles(self, name: str) -> list[device_profile_pb2.DeviceProfile]:
        """Return tenant profiles whose names exactly match the requested name."""

        listed = self.profiles.List(
            device_profile_pb2.ListDeviceProfilesRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
                search=name,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return [self.get_profile(item.id) for item in listed.result if item.name == name]

    def adr_algorithms(self) -> dict[str, str]:
        """Return registered ADR algorithm IDs and display names."""

        response = self.profiles.ListAdrAlgorithms(
            empty_pb2.Empty(),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return {item.id: item.name for item in response.result}

    def create_profile(self, profile: device_profile_pb2.DeviceProfile) -> str:
        """Create one fully populated device-profile clone."""

        return self.profiles.Create(
            device_profile_pb2.CreateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        ).id

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace one complete device profile without dropping codec fields."""

        self.profiles.Update(
            device_profile_pb2.UpdateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def delete_profile(self, profile_id: str) -> None:
        """Delete one exact profile created by the guarded pilot operation."""

        self.profiles.Delete(
            device_profile_pb2.DeleteDeviceProfileRequest(id=profile_id),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def update_device(self, device: device_pb2.Device) -> None:
        """Replace one device while preserving its complete contract."""

        self.devices.Update(
            device_pb2.UpdateDeviceRequest(device=device),
            metadata=self.settings.metadata,
            timeout=20,
        )


def _pilot_clone(
    source: device_profile_pb2.DeviceProfile,
    *,
    profile_id: str = "",
) -> device_profile_pb2.DeviceProfile:
    """Return the exact isolated DR0-DR2 clone contract."""

    pilot = device_profile_pb2.DeviceProfile()
    pilot.CopyFrom(source)
    pilot.id = profile_id
    pilot.name = PILOT_PROFILE_NAME
    pilot.description = PILOT_PROFILE_DESCRIPTION
    pilot.adr_algorithm_id = PILOT_ADR_ALGORITHM_ID
    return pilot


def _require_matching_profile(
    source: device_profile_pb2.DeviceProfile,
    pilot: device_profile_pb2.DeviceProfile,
) -> None:
    """Reject reuse of a same-named profile with any divergent contract field."""

    expected = _pilot_clone(source, profile_id=pilot.id)
    if expected.SerializeToString(deterministic=True) != pilot.SerializeToString(
        deterministic=True
    ):
        raise ValueError(f"Existing profile does not match required contract: {pilot.name}")


def apply_dr2_pilot(
    manager: MilesightReliabilityManager,
    *,
    apply: bool,
    targets: tuple[MilesightTarget, ...] = (PILOT_TARGET,),
) -> dict[str, Any]:
    """Plan or apply the weak-node profile without changing unselected peers."""

    inventory = manager.inventory()
    co2_names = [item.name for item in TARGETS if item.family == "em500-co2"]
    candidate_names = {item.name for item in PILOT_CANDIDATES}
    target_names = [item.name for item in targets]
    if not target_names or len(target_names) != len(set(target_names)):
        raise ValueError("At least one unique DR2 pilot target is required")
    if any(name not in candidate_names for name in target_names):
        raise ValueError("DR2 pilot targets are limited to EM500-CO2 units 5, 6, and 8")
    existing = manager.named_profiles(PILOT_PROFILE_NAME)
    if len(existing) > 1:
        raise ValueError(f"Multiple profiles are named {PILOT_PROFILE_NAME}")
    pilot_profile_id = existing[0].id if existing else None
    source_profile_ids = {inventory[name].device_profile_id for name in co2_names}
    source_profile_ids.discard(pilot_profile_id)
    if len(source_profile_ids) != 1:
        raise ValueError("EM500-CO2 devices do not have one identifiable source profile")
    source_profile_id = source_profile_ids.pop()
    source = manager.get_profile(source_profile_id)
    if not source.supports_otaa or not source.adr_algorithm_id:
        raise ValueError("Source profile must retain OTAA and an ADR algorithm")
    algorithms = manager.adr_algorithms()
    if PILOT_ADR_ALGORITHM_ID not in algorithms:
        raise ValueError(f"ADR algorithm is not registered: {PILOT_ADR_ALGORITHM_ID}")
    if existing:
        pilot = existing[0]
        _require_matching_profile(source, pilot)
    else:
        pilot = _pilot_clone(source)
    valid_profile_ids = {source_profile_id, pilot_profile_id}
    if any(inventory[name].device_profile_id not in valid_profile_ids for name in co2_names):
        raise ValueError("An EM500-CO2 device is assigned to an unexpected profile")
    queues_before = {name: manager.queue_count(inventory[name].dev_eui) for name in co2_names}
    if any(queues_before.values()):
        raise ValueError("At least one EM500-CO2 downlink queue is not empty")
    report: dict[str, Any] = {
        "schema_version": 1,
        "operation": "unit-5-dr2-adr-pilot",
        "apply": apply,
        "recorded_at": _utc_now(),
        "devices": [{"name": target.name, "dev_eui": target.dev_eui} for target in targets],
        "source_profile_id": source_profile_id,
        "source_profile_name": source.name,
        "pilot_profile_id": pilot_profile_id,
        "pilot_profile_name": PILOT_PROFILE_NAME,
        "source_adr_algorithm_id": source.adr_algorithm_id,
        "adr_algorithm_id": PILOT_ADR_ALGORITHM_ID,
        "adr_algorithm_name": algorithms[PILOT_ADR_ALGORITHM_ID],
        "dr_ceiling": {"source": "adr_algorithm", "max_dr": 2},
        "inherited_supported_uplink_data_rates": list(source.supported_uplink_data_rates),
        "queues_before": queues_before,
        "profile_created": False,
        "device_updated": False,
        "updated_devices": [],
        "rollback_performed": False,
    }
    if len(targets) == 1:
        report["device"] = report["devices"][0]
    if not apply:
        return report
    created_profile_id: str | None = None
    if pilot_profile_id is None:
        pilot_profile_id = manager.create_profile(pilot)
        created_profile_id = pilot_profile_id
        report["pilot_profile_id"] = pilot_profile_id
        report["profile_created"] = True
        try:
            _require_matching_profile(source, manager.get_profile(pilot_profile_id))
        except (grpc.RpcError, ValueError):
            manager.delete_profile(pilot_profile_id)
            report["created_profile_removed"] = True
            raise
    originals: dict[str, device_pb2.Device] = {}
    original_profile_ids = {name: inventory[name].device_profile_id for name in co2_names}
    changed_names: list[str] = []
    for name in target_names:
        original = device_pb2.Device()
        original.CopyFrom(inventory[name])
        originals[name] = original
    try:
        for name in target_names:
            if inventory[name].device_profile_id == pilot_profile_id:
                continue
            updated = device_pb2.Device()
            updated.CopyFrom(inventory[name])
            updated.device_profile_id = pilot_profile_id
            manager.update_device(updated)
            changed_names.append(name)
        report["device_updated"] = bool(changed_names)
        report["updated_devices"] = changed_names
        verified = manager.inventory()
        if any(verified[name].device_profile_id != pilot_profile_id for name in target_names):
            raise ValueError("A pilot device profile assignment did not persist")
        if any(
            verified[name].device_profile_id != original_profile_ids[name]
            for name in co2_names
            if name not in target_names
        ):
            raise ValueError("An unselected EM500-CO2 profile changed unexpectedly")
        _require_matching_profile(source, manager.get_profile(pilot_profile_id))
        queues_after = {
            name: manager.queue_count(verified[name].dev_eui) for name in co2_names
        }
        if any(queues_after.values()):
            raise ValueError("Profile apply left an EM500-CO2 queue non-empty")
        report["queues_after"] = queues_after
        report["applied_at"] = _utc_now()
        report["evaluate_after"] = (
            datetime.fromtimestamp(
                datetime.now(timezone.utc).timestamp() + 24 * 60 * 60,
                tz=timezone.utc,
            )
            .isoformat()
            .replace("+00:00", "Z")
        )
    except (grpc.RpcError, ValueError):
        for name in reversed(changed_names):
            manager.update_device(originals[name])
            report["rollback_performed"] = True
        if created_profile_id is not None:
            manager.delete_profile(created_profile_id)
            report["created_profile_removed"] = True
        raise
    return report


def _captured_delivery(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return redacted fields that correlate one queued downlink."""

    return {
        "description": description,
        "time": body.get("time"),
        "queue_item_id": body.get("queueItemId"),
        "acknowledged": body.get("acknowledged"),
        "f_cnt_down": body.get("fCntDown"),
        "gateway_id": body.get("gatewayId"),
    }


def _captured_fresh_event(description: str, body: dict[str, Any]) -> dict[str, Any]:
    """Return non-secret join or uplink evidence emitted after a command."""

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
    """Send one confirmed setting and capture device-receipt evidence."""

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
    manager: MilesightReliabilityManager,
    feature: str,
    apply: bool,
    capture_timeout: float,
    targets: tuple[MilesightTarget, ...] = TARGETS,
) -> dict[str, Any]:
    """Plan or apply one setting to all nine exact active Milesight targets."""

    query = milesight_feature_downlink(feature)
    inventory = manager.inventory()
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


def _operation_succeeded(report: dict[str, Any]) -> bool:
    """Return whether a live operation met its complete proof contract."""

    if not report["apply"]:
        return True
    if report["operation"] == "unit-5-dr2-adr-pilot":
        return bool(report.get("applied_at"))
    return report.get("successful_targets") == report.get("target_count")


def main() -> int:
    """Plan by default; require explicit apply and a durable report for mutation."""

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation",
        choices=("dr2-pilot", *FEATURE_COMMANDS),
    )
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--capture-timeout", type=float, default=900)
    parser.add_argument(
        "--target",
        action="append",
        choices=[item.name for item in TARGETS],
        help="Limit an operation to an exact device name; may be repeated",
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.capture_timeout <= 0:
        parser.error("--capture-timeout must be positive")
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")
    try:
        settings = load_settings(args.env_file)
        manager = MilesightReliabilityManager(settings)
        if args.operation == "dr2-pilot":
            selected_names = set(args.target or (PILOT_TARGET.name,))
            targets = tuple(item for item in TARGETS if item.name in selected_names)
            report = apply_dr2_pilot(manager, apply=args.apply, targets=targets)
        else:
            selected_names = set(args.target or ())
            targets = tuple(
                item for item in TARGETS if not selected_names or item.name in selected_names
            )
            report = apply_fleet_feature(
                settings=settings,
                manager=manager,
                feature=args.operation,
                apply=args.apply,
                capture_timeout=args.capture_timeout,
                targets=targets,
            )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"Milesight reliability operation failed: {error}", file=sys.stderr)
        return 1
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if _operation_succeeded(report) else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "FEATURE_COMMANDS",
    "FEATURE_RESPONSES",
    "PILOT_ADR_ALGORITHM_ID",
    "PILOT_CANDIDATES",
    "PILOT_PROFILE_NAME",
    "PILOT_TARGET",
    "TARGETS",
    "MilesightReliabilityManager",
    "MilesightTarget",
    "apply_dr2_pilot",
    "apply_feature_to_device",
    "apply_fleet_feature",
    "milesight_feature_downlink",
]
