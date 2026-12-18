"""Provision live PurpleAir ThingsBoard and InfluxDB sink identities."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sensors.influxdb.management.influxdb_api import resolve_bucket_id
from sensors.influxdb.management.influxdb_auth import (
    load_config,
    load_request_context,
    token_request_context,
)
from sensors.purpleair import thingsboard_device as _device_profile
from sensors.purpleair.environment import (
    write_private_environment_file as _write_private_environment_file,
)
from sensors.purpleair.provisioning.influxdb_authorization import ensure_bucket_write_token
from sensors.thingsboard import thingsboard_reference_device as _reference_device
from sensors.thingsboard.thingsboard_auth import load_authenticated_session
from sensors.transport.service_config import is_placeholder


def _required_config_value(config: dict[str, Any], key: str) -> str:
    """Return one configured non-placeholder string.

    Args:
        config: InfluxDB configuration mapping.
        key: Required setting name.

    Returns:
        Configured literal value.

    Raises:
        ValueError: If the setting is absent, non-string, or a placeholder.
    """

    value = config.get(key)
    if not isinstance(value, str) or is_placeholder(value):
        raise ValueError(f"InfluxDB config requires {key}")
    return value


def provision_purpleair_sinks(
    *,
    thingsboard_config: Path,
    influxdb_config: Path,
    env_output: Path,
    sensor_url: str,
    bucket_name: str,
    purpleair_api_key: str,
    influxdb_write_url: str,
    influxdb_admin_token: str = "",
) -> dict[str, Any]:
    """Provision both sink identities and atomically hand off runtime values.

    Args:
        thingsboard_config: Authenticated ThingsBoard configuration path.
        influxdb_config: Authenticated InfluxDB configuration path.
        env_output: Private collector environment-file destination.
        sensor_url: Collector-local PurpleAir JSON endpoint.
        bucket_name: Exact InfluxDB destination bucket.
        purpleair_api_key: PurpleAir API credential to write to the private environment.
        influxdb_write_url: Collector-visible InfluxDB endpoint.
        influxdb_admin_token: Optional operator token replacing configured session auth.

    Returns:
        Credential-free provisioning report with created-state and sink identities.

    Raises:
        OSError: If configuration or environment files cannot be read or written.
        ValueError: If a sink contract, profile, or environment value is invalid.
    """

    thingsboard_session = load_authenticated_session(thingsboard_config)
    device, device_created = _reference_device.ensure_device(
        thingsboard_session,
        profile=_device_profile.DEVICE_PROFILE,
    )
    current_device_id = _reference_device.device_id(device)
    _reference_device.update_server_attributes(
        thingsboard_session,
        current_device_id=current_device_id,
        attributes=_device_profile.server_attributes(sensor_url),
    )
    device_token = _reference_device.access_token(
        thingsboard_session,
        current_device_id=current_device_id,
    )

    # An operator token needs no sign-in with the configured credentials.
    influxdb_context = (
        token_request_context(
            load_config(influxdb_config), influxdb_admin_token, auth_mode="operator-token"
        )
        if influxdb_admin_token
        else load_request_context(influxdb_config)
    )
    org_id = _required_config_value(influxdb_context.config, "org_id")
    org = _required_config_value(influxdb_context.config, "org")
    bucket_id = resolve_bucket_id(
        influxdb_context,
        org_id=org_id,
        bucket_name=bucket_name,
    )
    influxdb_token, influxdb_authorization_created = ensure_bucket_write_token(
        influxdb_context,
        org_id=org_id,
        bucket_id=bucket_id,
    )
    _write_private_environment_file(
        env_output,
        {
            "PURPLEAIR_API_KEY": purpleair_api_key,
            "PURPLEAIR_SENSOR_INDEX": _device_profile.SENSOR_INDEX,
            "THINGSBOARD_URL": thingsboard_session.base_url,
            "THINGSBOARD_DEVICE_TOKEN": device_token,
            "INFLUXDB_URL": influxdb_write_url,
            "INFLUXDB_ORG": org,
            "INFLUXDB_BUCKET": bucket_name,
            "INFLUXDB_TOKEN": influxdb_token,
        },
    )
    return {
        "thingsboardDeviceId": current_device_id,
        "thingsboardDeviceCreated": device_created,
        "influxdbAuthorizationCreated": influxdb_authorization_created,
        "influxdbBucket": bucket_name,
        "sensorIndex": _device_profile.SENSOR_INDEX,
        "sensorUrl": sensor_url,
        "environmentFile": str(env_output),
    }


__all__ = ["provision_purpleair_sinks"]
