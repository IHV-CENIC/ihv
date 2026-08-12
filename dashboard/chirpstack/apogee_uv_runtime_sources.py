"""Collect current Apogee UV evidence from its three live runtime providers."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import grpc

from dashboard.chirpstack.apogee_uv_contract import (
    CHIRPSTACK_DEV_EUI,
    THINGSBOARD_DEVICE_NAME,
    UV_FIELD,
)
from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings
from dashboard.chirpstack.sync_influxdb_integration_token import (
    InfluxIntegrationSynchronizer,
    probe_v2_token,
)
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_transport import session_request
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    fetch_device_infos,
)


def _timestamp_ms(value: str) -> int:
    """Convert one RFC 3339 timestamp to Unix milliseconds.

    Args:
        value: RFC 3339 timestamp text from a ChirpStack event.

    Returns:
        Unix timestamp in milliseconds.
    """

    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


def latest_chirpstack_uplink(
    settings: ChirpStackSettings,
    *,
    timeout_seconds: float = 5,
) -> dict[str, Any]:
    """Read the newest retained uplink from ChirpStack's device event stream.

    Args:
        settings: Authenticated ChirpStack connection settings.
        timeout_seconds: Maximum retained-event stream duration.

    Returns:
        Newest valid Apogee uplink event payload.

    Raises:
        grpc.RpcError: If ChirpStack fails before the expected stream deadline.
        ValueError: If ChirpStack retains no valid Apogee uplink event.
    """

    client = ChirpStackClient(settings)
    latest: dict[str, Any] | None = None
    try:
        stream = client.stream_device_events(
            CHIRPSTACK_DEV_EUI,
            timeout=timeout_seconds,
        )
        for item in stream:
            if item.description != "up":
                continue
            event = json.loads(item.body)
            if not isinstance(event, dict) or not isinstance(event.get("time"), str):
                continue
            if latest is None or _timestamp_ms(event["time"]) > _timestamp_ms(latest["time"]):
                latest = event
    except grpc.RpcError as error:
        if error.code() != grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
    if latest is None:
        raise ValueError("ChirpStack retained no Apogee uplink event")
    return latest


def latest_thingsboard_telemetry(config_path: Path) -> dict[str, Any]:
    """Read the latest raw, canonical, and frame-counter telemetry values.

    Args:
        config_path: ThingsBoard credential configuration file.

    Returns:
        Latest ThingsBoard values keyed by telemetry name.

    Raises:
        ValueError: If the Apogee device is ambiguous, lacks an ID, or returns a
            non-object telemetry payload.
    """

    session = load_authenticated_session(config_path)
    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == THINGSBOARD_DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one ThingsBoard {THINGSBOARD_DEVICE_NAME} device, found {len(matches)}"
        )
    current_id = device_id(matches[0])
    if current_id is None:
        raise ValueError(f"ThingsBoard {THINGSBOARD_DEVICE_NAME} device has no ID")
    keys = ("data_data_sum", f"data_{UV_FIELD}", "f_cnt")
    query = urlencode({"keys": ",".join(keys), "useStrictDataTypes": "true"})
    payload = session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{current_id}/values/timeseries?{query}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard returned a non-object telemetry payload")
    return payload


def influx_write_probe(settings: ChirpStackSettings) -> int:
    """Probe the configured SDI-12-LS InfluxDB token without writing a point.

    Args:
        settings: Authenticated ChirpStack connection settings.

    Returns:
        InfluxDB token-probe HTTP status.

    Raises:
        ValueError: If the SDI-12-LS integration is not unique.
    """

    integrations = [
        item
        for name, item in InfluxIntegrationSynchronizer(settings).integrations()
        if name == "SDI-12-LS"
    ]
    if len(integrations) != 1:
        raise ValueError(
            f"Expected one SDI-12-LS InfluxDB integration, found {len(integrations)}"
        )
    return probe_v2_token(integrations[0], token=integrations[0].token)


__all__ = [
    "influx_write_probe",
    "latest_chirpstack_uplink",
    "latest_thingsboard_telemetry",
]
