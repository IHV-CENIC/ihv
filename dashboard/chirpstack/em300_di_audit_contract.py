"""Define the canonical EM300-DI identity and its redacted audit report policy."""

from __future__ import annotations

from datetime import datetime
from typing import Any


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


def build_report(
    *,
    chirpstack: dict[str, Any],
    thingsboard: dict[str, Any],
    influxdb: dict[str, Any],
    recorded_at: str,
) -> dict[str, Any]:
    """Build the secret-redacted diagnosis and guarded field-recovery instructions.

    Args:
        chirpstack: Device, profile, queue, and integration state from ChirpStack.
        thingsboard: Latest telemetry and post-migration evidence from ThingsBoard.
        influxdb: Shared integration contract and credential probe result.
        recorded_at: RFC 3339 timestamp that closes the audit window.

    Returns:
        Stable JSON-compatible audit output, including the diagnosis and recovery criteria.
    """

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
    active_source_matches = thingsboard["application_id"] == chirpstack["application_id"]
    if not active_source_matches:
        result = "alternate-chirpstack-source-requires-reconciliation"
    elif silent_hours < 24:
        result = "monitor-before-field-intervention"
    else:
        result = "field-intervention-required"
    influxdb_status = influxdb["configured_token_probe_http_status"]
    if influxdb_status == 204 and not active_source_matches:
        influxdb_issue = "active-source-bypasses-verified-integration"
    elif influxdb_status == 204:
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
            "active_source_matches_configured_chirpstack": active_source_matches,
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
                (
                    "The active ThingsBoard application_id matches the configured "
                    "ChirpStack application."
                ),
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


__all__ = [
    "DEVICE_NAME",
    "DEV_EUI",
    "THINGSBOARD_ACCESS_TOKEN_VARIABLE",
    "UPLINK_KEYS",
    "build_report",
]
