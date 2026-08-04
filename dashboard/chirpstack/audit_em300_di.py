#!/usr/bin/env python3
"""Audit the stale EM300-DI across ChirpStack, ThingsBoard, and InfluxDB."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

import grpc
from chirpstack_api.api import (
    application_pb2,
    application_pb2_grpc,
    device_pb2,
    device_profile_pb2,
    device_profile_pb2_grpc,
)

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.sync_influxdb_integration_token import (
    InfluxIntegrationSynchronizer,
    probe_v2_token,
)
from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    load_authenticated_session,
    session_request,
)
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    fetch_device_infos,
    fetch_timeseries_keys,
)
from dashboard.thingsboard.thingsboard_telemetry_reads import fetch_timeseries_rows
from scripts.json_helpers import write_json


DEVICE_NAME = "EM300-DI"
DEV_EUI = "24e124136f206762"
THINGSBOARD_ACCESS_TOKEN_VARIABLE = "ThingsBoardAccessToken"
UPLINK_KEYS = (
    "data_battery",
    "data_humidity",
    "data_pulse_conv",
    "data_temperature",
    "data_water",
    "data_water_conv",
    "dr",
    "f_cnt",
    "f_port",
    "rssi",
    "snr",
)


def _utc_now() -> str:
    """Return the current UTC time in a JSON-friendly form."""

    return datetime.now(tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _timestamp(value: object) -> str | None:
    """Return a protobuf timestamp as UTC text when it is populated."""

    if not getattr(value, "seconds", 0):
        return None
    return value.ToJsonString()


def _timestamp_ms(value: object) -> int | None:
    """Return a protobuf timestamp as Unix milliseconds when it is populated."""

    seconds = getattr(value, "seconds", 0)
    if not seconds:
        return None
    nanos = getattr(value, "nanos", 0)
    return seconds * 1000 + nanos // 1_000_000


def _iso_from_ms(value: int) -> str:
    """Render a Unix-millisecond timestamp as UTC text."""

    return (
        datetime.fromtimestamp(value / 1000, tz=timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _enum_name(message: object, field_name: str, value: int) -> str:
    """Resolve one protobuf enum field without importing generated enum aliases."""

    field = message.DESCRIPTOR.fields_by_name[field_name]
    return field.enum_type.values_by_number[value].name


class ChirpStackEm300Reader:
    """Read the EM300-DI and its secret-backed integration contracts without mutating them."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        self.settings = settings
        self.client = ChirpStackClient(settings)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.client.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.client.channel)

    def _application_items(self) -> list[application_pb2.ApplicationListItem]:
        """Return all configured applications for the selected tenant."""

        response = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return list(response.result)

    def _device(
        self, application_id: str
    ) -> tuple[device_pb2.DeviceListItem, device_pb2.Device]:
        """Return the exact target list item and complete device resource."""

        response = self.client.devices.List(
            device_pb2.ListDevicesRequest(limit=100, application_id=application_id),
            metadata=self.settings.metadata,
            timeout=20,
        )
        matches = [item for item in response.result if item.dev_eui == DEV_EUI]
        if len(matches) != 1 or matches[0].name != DEVICE_NAME:
            raise ValueError("Expected one EM300-DI with the canonical DevEUI")
        item = matches[0]
        device = self.client.devices.Get(
            device_pb2.GetDeviceRequest(dev_eui=DEV_EUI),
            metadata=self.settings.metadata,
            timeout=20,
        ).device
        return item, device

    def _token_collisions(
        self,
        applications: list[application_pb2.ApplicationListItem],
        target: device_pb2.Device,
    ) -> list[str]:
        """Return peers that incorrectly reuse the target ThingsBoard device token."""

        target_token = target.variables.get(THINGSBOARD_ACCESS_TOKEN_VARIABLE)
        if not target_token:
            raise ValueError("EM300-DI has no ThingsBoard access-token variable")
        collisions: list[str] = []
        for application in applications:
            listed = self.client.devices.List(
                device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            for item in listed.result:
                if item.dev_eui == DEV_EUI:
                    continue
                peer = self.client.devices.Get(
                    device_pb2.GetDeviceRequest(dev_eui=item.dev_eui),
                    metadata=self.settings.metadata,
                    timeout=20,
                ).device
                if peer.variables.get(THINGSBOARD_ACCESS_TOKEN_VARIABLE) == target_token:
                    collisions.append(peer.name)
        return sorted(collisions)

    def collect(self) -> tuple[dict[str, Any], int]:
        """Collect the target's redacted server state and return its last-seen epoch."""

        applications = self._application_items()
        application_matches = [item for item in applications if item.name == DEVICE_NAME]
        if len(application_matches) != 1:
            raise ValueError(
                f"Expected one application named {DEVICE_NAME}, "
                f"found {len(application_matches)}"
            )
        application = application_matches[0]
        item, device = self._device(application.id)
        last_seen_ms = _timestamp_ms(item.last_seen_at)
        if last_seen_ms is None:
            raise ValueError("EM300-DI has no ChirpStack last-seen timestamp")
        activation = self.client.devices.GetActivation(
            device_pb2.GetDeviceActivationRequest(dev_eui=DEV_EUI),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_activation
        keys = self.client.devices.GetKeys(
            device_pb2.GetDeviceKeysRequest(dev_eui=DEV_EUI),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_keys
        profile = self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=device.device_profile_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_profile
        integrations = self.applications.ListIntegrations(
            application_pb2.ListIntegrationsRequest(application_id=application.id),
            metadata=self.settings.metadata,
            timeout=20,
        )
        integration_kind = application_pb2.IntegrationListItem.DESCRIPTOR.fields_by_name[
            "kind"
        ].enum_type
        integration_names = sorted(
            integration_kind.values_by_number[item.kind].name for item in integrations.result
        )
        return (
            {
                "application": application.name,
                "name": item.name,
                "dev_eui": item.dev_eui,
                "last_seen_at": _timestamp(item.last_seen_at),
                "is_disabled": device.is_disabled,
                "device_profile": {
                    "name": profile.name,
                    "region": _enum_name(profile, "region", profile.region),
                    "mac_version": _enum_name(profile, "mac_version", profile.mac_version),
                    "supports_otaa": profile.supports_otaa,
                    "supports_class_b": profile.supports_class_b,
                    "supports_class_c": profile.supports_class_c,
                    "uplink_interval_seconds": profile.uplink_interval,
                },
                "join_eui": device.join_eui,
                "otaa_keys_configured": bool(keys.nwk_key or keys.app_key),
                "retained_activation": bool(activation.dev_addr),
                "retained_activation_frame_counters": {
                    "f_cnt_up": activation.f_cnt_up,
                    "n_f_cnt_down": activation.n_f_cnt_down,
                    "a_f_cnt_down": activation.a_f_cnt_down,
                },
                "last_status": {
                    "battery_level_percent": round(item.device_status.battery_level, 2),
                    "margin_db": item.device_status.margin,
                },
                "queue_count": self.client.queue_count(DEV_EUI),
                "integrations": integration_names,
                "thingsboard_access_token_configured": True,
                "thingsboard_access_token_collision_devices": self._token_collisions(
                    applications, device
                ),
            },
            last_seen_ms,
        )


def collect_influxdb(settings: ChirpStackSettings) -> dict[str, Any]:
    """Read and probe the shared InfluxDB v2 integration without exposing its token."""

    integrations = InfluxIntegrationSynchronizer(settings).integrations()
    matches = [(name, item) for name, item in integrations if name == DEVICE_NAME]
    if len(matches) != 1:
        raise ValueError(f"Expected one EM300-DI InfluxDB integration, found {len(matches)}")
    _, target = matches[0]
    contracts = {
        (item.endpoint, item.organization, item.bucket, item.version)
        for _, item in integrations
    }
    tokens = {item.token for _, item in integrations}
    return {
        "application_count": len(integrations),
        "version": _enum_name(target, "version", target.version),
        "organization": target.organization,
        "bucket": target.bucket,
        "same_non_secret_contract_across_fleet": len(contracts) == 1,
        "same_token_across_fleet": len(tokens) == 1,
        "configured_token_probe_http_status": probe_v2_token(target, token=target.token),
        "token_in_report": False,
    }


def _latest_payload(
    session: ThingsBoardSession, current_device_id: str, keys: list[str]
) -> dict[str, Any]:
    """Read one latest ThingsBoard value per telemetry key."""

    query = urlencode({"keys": ",".join(keys), "useStrictDataTypes": "true"})
    payload = session_request(
        session,
        path=(f"/api/plugins/telemetry/DEVICE/{current_device_id}/values/timeseries?{query}"),
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard latest telemetry response is not an object")
    return payload


def _latest_rows(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Normalize a latest-timeseries response to one row per key."""

    normalized: dict[str, dict[str, Any]] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list) or len(rows) != 1:
            continue
        row = rows[0]
        if isinstance(row, dict) and isinstance(row.get("ts"), int):
            normalized[key] = row
    return normalized


def collect_thingsboard(
    config_path: Path,
    *,
    chirpstack_last_seen_ms: int,
    recorded_at_ms: int,
) -> dict[str, Any]:
    """Collect the target's latest telemetry and its post-ChirpStack evidence window."""

    session = load_authenticated_session(config_path)
    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one ThingsBoard EM300-DI, found {len(matches)}")
    info = matches[0]
    current_device_id = device_id(info)
    if current_device_id is None:
        raise ValueError("ThingsBoard EM300-DI has no device ID")
    keys = fetch_timeseries_keys(session, device_id=current_device_id)
    latest = _latest_rows(_latest_payload(session, current_device_id, keys))
    missing_uplink_keys = sorted(set(UPLINK_KEYS) - set(latest))
    if missing_uplink_keys:
        raise ValueError(f"EM300-DI is missing latest keys: {', '.join(missing_uplink_keys)}")
    uplink_timestamps = {latest[key]["ts"] for key in UPLINK_KEYS}
    if len(uplink_timestamps) != 1:
        raise ValueError("EM300-DI latest uplink keys do not share one timestamp")
    latest_uplink_ms = uplink_timestamps.pop()
    later_rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=("f_cnt",),
        start_ts=chirpstack_last_seen_ms + 1,
        end_ts=recorded_at_ms,
        limit=100_000,
    ).get("f_cnt", [])
    if len(later_rows) == 100_000:
        raise ValueError("Post-ChirpStack ThingsBoard query reached its safety limit")
    return {
        "name": DEVICE_NAME,
        "active": info.get("active"),
        "telemetry_keys": keys,
        "latest_uplink_at": _iso_from_ms(latest_uplink_ms),
        "latest_uplink": {key: latest[key].get("value") for key in UPLINK_KEYS},
        "post_chirpstack_last_seen_frame_counter_rows": {
            "count": len(later_rows),
            "first_at": _iso_from_ms(later_rows[0]["ts"]) if later_rows else None,
            "last_at": _iso_from_ms(later_rows[-1]["ts"]) if later_rows else None,
        },
    }


def build_report(
    *,
    chirpstack: dict[str, Any],
    thingsboard: dict[str, Any],
    influxdb: dict[str, Any],
    recorded_at: str,
) -> dict[str, Any]:
    """Build the redacted audit conclusion and guarded field recovery instructions."""

    server_ready = (
        chirpstack["is_disabled"] is False
        and chirpstack["device_profile"]["supports_otaa"] is True
        and chirpstack["otaa_keys_configured"] is True
        and chirpstack["thingsboard_access_token_configured"] is True
        and chirpstack["thingsboard_access_token_collision_devices"] == []
        and chirpstack["queue_count"] == 0
        and set(chirpstack["integrations"]) == {"INFLUX_DB", "MQTT_GLOBAL", "THINGS_BOARD"}
    )
    latest_uplink = datetime.fromisoformat(
        thingsboard["latest_uplink_at"].replace("Z", "+00:00")
    )
    recorded = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
    silent_hours = (recorded - latest_uplink).total_seconds() / 3600
    if silent_hours < 24:
        result = "monitor-before-field-intervention"
    else:
        result = "field-intervention-required"
    influxdb_status = influxdb["configured_token_probe_http_status"]
    if influxdb_status == 204:
        influxdb_issue = "none-observed"
    elif influxdb_status == 401:
        influxdb_issue = "fleet-wide-invalid-shared-token"
    else:
        influxdb_issue = f"unverified-http-{influxdb_status}"
    return {
        "schema_version": 1,
        "recorded_at": recorded_at,
        "device": {"name": DEVICE_NAME, "dev_eui": DEV_EUI},
        "chirpstack": chirpstack,
        "thingsboard": thingsboard,
        "influxdb": influxdb,
        "diagnosis": {
            "result": result,
            "server_contract_ready": server_ready,
            "silent_hours": round(silent_hours, 3),
            "class_a_downlink_requires_device_uplink": True,
            "downlink_queued": chirpstack["queue_count"] > 0,
            "server_mutations": 0,
            "thingsboard_integration_issue": False,
            "influxdb_issue": influxdb_issue,
            "chirpstack_last_seen_is_not_authoritative_for_outage_start": (
                thingsboard["post_chirpstack_last_seen_frame_counter_rows"]["count"] > 0
            ),
        },
        "field_recovery": {
            "factory_reset": "do-not-use",
            "steps": [
                "Quick-press the internal power button and confirm that the LED lights.",
                "If the LED is off, hold the button for more than three seconds to power on.",
                "Read the device with Milesight ToolBox over NFC before changing settings.",
                (
                    "Verify OTAA, JoinEUI 24E124C0002A0001, US915 channels, and a "
                    "10-minute interval."
                ),
                (
                    "Enable Rejoin Mode, Data Storage, and Data Retransmission, then "
                    "write and reread."
                ),
                (
                    "Power-cycle without factory reset and wait for an OTAA join plus "
                    "periodic uplink."
                ),
                (
                    "If it stays silent, inspect siting/obstructions and replace the "
                    "ER18505 battery."
                ),
            ],
            "success_criteria": [
                "ChirpStack records a newer join or uplink for the canonical DevEUI.",
                "ThingsBoard records the same uplink timestamp and decoded EM300-DI values.",
                "The application downlink queue remains empty.",
                (
                    "InfluxDB is verified only after the fleet-wide shared token returns "
                    "HTTP 204."
                ),
            ],
        },
        "official_references": [
            "https://resource.milesight.com/milesight/iot/document/em300-di-user-guide-en.pdf",
            "https://www.milesight.com/products/docs/en/em300-di/steps/em300/em300-di-hardware-introduction.html",
        ],
    }


def main() -> int:
    """Run the live read-only audit and write its secret-redacted report."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--chirpstack-env", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("dashboard/chirpstack/reconciliation/em300-di-audit.json"),
    )
    args = parser.parse_args()
    recorded_at = _utc_now()
    recorded_at_ms = int(
        datetime.fromisoformat(recorded_at.replace("Z", "+00:00")).timestamp() * 1000
    )
    try:
        settings = load_settings(args.chirpstack_env)
        chirpstack, last_seen_ms = ChirpStackEm300Reader(settings).collect()
        report = build_report(
            chirpstack=chirpstack,
            thingsboard=collect_thingsboard(
                args.thingsboard_config,
                chirpstack_last_seen_ms=last_seen_ms,
                recorded_at_ms=recorded_at_ms,
            ),
            influxdb=collect_influxdb(settings),
            recorded_at=recorded_at,
        )
    except (grpc.RpcError, HTTPError, URLError, OSError, ValueError) as error:
        print(f"EM300-DI audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(f"EM300-DI audit: {report['diagnosis']['result']}")
    print(f"Latest ThingsBoard uplink: {report['thingsboard']['latest_uplink_at']}")
    print(f"Report: {args.report}")
    return 0


__all__ = [
    "ChirpStackEm300Reader",
    "build_report",
    "collect_influxdb",
    "collect_thingsboard",
]


if __name__ == "__main__":
    raise SystemExit(main())
