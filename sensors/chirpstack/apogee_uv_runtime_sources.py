"""Collect current Apogee UV evidence from ThingsBoard and InfluxDB."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from sensors.inventory.apogee_uv_contract import (
    THINGSBOARD_DEVICE_NAME,
    UV_FIELD,
)
from sensors.chirpstack.integrations.application_integrations import (
    ChirpStackIntegrationClient,
)
from sensors.chirpstack.client import ChirpStackSettings
from sensors.chirpstack.integrations.sync_influxdb_integration_token import probe_v2_token
from sensors.thingsboard.thingsboard_auth import load_authenticated_session
from sensors.thingsboard.thingsboard_reference_device import require_device_id
from sensors.thingsboard.thingsboard_transport import session_request


def latest_thingsboard_telemetry(config_path: Path) -> dict[str, Any]:
    """Read the latest raw, canonical, and frame-counter telemetry values.

    Args:
        config_path: ThingsBoard credential configuration file.

    Returns:
        Latest ThingsBoard values keyed by telemetry name.

    Raises:
        ValueError: If the Apogee device is absent, lacks an ID, or returns a
            non-object telemetry payload.
    """

    session = load_authenticated_session(config_path)
    current_id = require_device_id(session, device_name=THINGSBOARD_DEVICE_NAME)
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
        for name, item in ChirpStackIntegrationClient(settings).influxdb_integrations()
        if name == "SDI-12-LS"
    ]
    if len(integrations) != 1:
        raise ValueError(
            f"Expected one SDI-12-LS InfluxDB integration, found {len(integrations)}"
        )
    return probe_v2_token(integrations[0], token=integrations[0].token)


__all__ = [
    "influx_write_probe",
    "latest_thingsboard_telemetry",
]
