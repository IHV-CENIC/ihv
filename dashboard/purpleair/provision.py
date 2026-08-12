"""Provision PurpleAir sink identities and render the private collector environment."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from dashboard.influxdb.influxdb_common import InfluxRequestContext, api_get_json
from dashboard.influxdb.influxdb_common import load_request_context
from dashboard.purpleair.environment import load_environment_value
from dashboard.purpleair.influxdb_authorization import ensure_bucket_write_token
from dashboard.purpleair.source import DEFAULT_SENSOR_URL
from dashboard.purpleair import thingsboard_device as _device_profile
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard import thingsboard_reference_device as _reference_device
from scripts.config_placeholders import is_placeholder


DEFAULT_INFLUXDB_CONFIG = Path("dashboard/influxdb-credentials.secret.yaml")
DEFAULT_THINGSBOARD_CONFIG = Path("dashboard/thingsboard-credentials.secret.yaml")
DEFAULT_ENV_OUTPUT = Path("tmp/purpleair.env")
DEFAULT_BUCKET_NAME = "ihv"
DEFAULT_INFLUXDB_WRITE_URL = (
    "http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local"
)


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


def _bucket_id(
    request_context: InfluxRequestContext,
    *,
    org_id: str,
    bucket_name: str,
) -> str:
    """Resolve one exact live InfluxDB bucket ID inside the selected organization.

    Args:
        request_context: Authenticated InfluxDB request settings.
        org_id: Organization identifier containing the bucket.
        bucket_name: Exact bucket name to resolve.

    Returns:
        Unique live bucket identifier.

    Raises:
        ValueError: If the response is malformed or has no unique usable match.
    """

    query = urlencode({"orgID": org_id, "name": bucket_name})
    payload = api_get_json(request_context, f"/api/v2/buckets?{query}")
    buckets = payload.get("buckets")
    if not isinstance(buckets, list):
        raise ValueError("InfluxDB bucket lookup returned no bucket list")
    exact = [
        bucket
        for bucket in buckets
        if isinstance(bucket, dict) and bucket.get("name") == bucket_name
    ]
    if len(exact) != 1:
        raise ValueError(
            f"InfluxDB bucket lookup expected one {bucket_name!r} result, found {len(exact)}"
        )
    identifier = exact[0].get("id")
    if not isinstance(identifier, str) or not identifier:
        raise ValueError(f"InfluxDB bucket {bucket_name!r} has no ID")
    return identifier


def _write_private_environment(path: Path, values: dict[str, str]) -> None:
    """Write a Kubernetes ``--from-env-file`` input without logging secrets.

    Args:
        path: Private environment-file destination.
        values: Literal one-line environment values.

    Raises:
        OSError: If the file cannot be created, secured, or written.
        ValueError: If a value contains a line break or NUL byte.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    unsafe = [key for key, value in values.items() if any(char in value for char in "\r\n\0")]
    if unsafe:
        raise ValueError(
            f"Environment values contain a line break or NUL: {', '.join(unsafe)}"
        )
    body = "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"
    path.write_text(body, encoding="utf-8")
    path.chmod(0o600)


def provision(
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

    influxdb_context = load_request_context(influxdb_config)
    if influxdb_admin_token:
        influxdb_context = replace(
            influxdb_context,
            headers={"Authorization": f"Token {influxdb_admin_token}"},
            auth_mode="operator-token",
        )
    org_id = _required_config_value(influxdb_context.config, "org_id")
    org = _required_config_value(influxdb_context.config, "org")
    bucket_id = _bucket_id(
        influxdb_context,
        org_id=org_id,
        bucket_name=bucket_name,
    )
    influxdb_token, influxdb_authorization_created = ensure_bucket_write_token(
        influxdb_context,
        org_id=org_id,
        bucket_id=bucket_id,
    )
    _write_private_environment(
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


def main() -> int:
    """Provision the live identities only with an explicit apply flag.

    Returns:
        Zero after printing the dry-run or applied provisioning report.

    Raises:
        ValueError: If an applied configuration or provider response is invalid.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--thingsboard-config", type=Path, default=DEFAULT_THINGSBOARD_CONFIG)
    parser.add_argument("--influxdb-config", type=Path, default=DEFAULT_INFLUXDB_CONFIG)
    parser.add_argument("--env-output", type=Path, default=DEFAULT_ENV_OUTPUT)
    parser.add_argument("--sensor-url", default=DEFAULT_SENSOR_URL)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--bucket", default=DEFAULT_BUCKET_NAME)
    parser.add_argument("--influxdb-write-url", default=DEFAULT_INFLUXDB_WRITE_URL)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print(
            json.dumps(
                {
                    "apply": False,
                    "deviceName": _device_profile.DEVICE_PROFILE.name,
                    "sensorIndex": _device_profile.SENSOR_INDEX,
                    "sensorUrl": args.sensor_url,
                    "influxdbBucket": args.bucket,
                    "environmentFile": str(args.env_output),
                },
                indent=2,
            )
        )
        return 0
    report = provision(
        thingsboard_config=args.thingsboard_config,
        influxdb_config=args.influxdb_config,
        env_output=args.env_output,
        sensor_url=args.sensor_url,
        bucket_name=args.bucket,
        purpleair_api_key=load_environment_value(
            args.env_file,
            "PURPLEAIR_API_KEY",
        ),
        influxdb_write_url=args.influxdb_write_url,
        influxdb_admin_token=os.environ.get("INFLUXDB_ADMIN_TOKEN", ""),
    )
    print(json.dumps({**report, "apply": True}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
