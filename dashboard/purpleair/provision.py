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
from dashboard.purpleair import thingsboard_device
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from scripts.config_placeholders import is_placeholder


DEFAULT_INFLUXDB_CONFIG = Path("dashboard/influxdb-credentials.secret.yaml")
DEFAULT_THINGSBOARD_CONFIG = Path("dashboard/thingsboard-credentials.secret.yaml")
DEFAULT_ENV_OUTPUT = Path("tmp/purpleair.env")
DEFAULT_BUCKET_NAME = "ihv"
DEFAULT_INFLUXDB_WRITE_URL = (
    "http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local"
)


def _required_config_value(config: dict[str, Any], key: str) -> str:
    """Return one configured non-placeholder string."""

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
    """Resolve one exact live InfluxDB bucket ID inside the selected organization."""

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
    """Write a Kubernetes ``--from-env-file`` input without logging secrets."""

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
    """Provision both sink identities and atomically hand off their runtime values."""

    thingsboard_session = load_authenticated_session(thingsboard_config)
    device, device_created = thingsboard_device.ensure_device(thingsboard_session)
    current_device_id = thingsboard_device.device_id(device)
    thingsboard_device.update_attributes(
        thingsboard_session,
        current_device_id=current_device_id,
        sensor_url=sensor_url,
    )
    device_token = thingsboard_device.access_token(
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
            "PURPLEAIR_SENSOR_INDEX": thingsboard_device.SENSOR_INDEX,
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
        "sensorIndex": thingsboard_device.SENSOR_INDEX,
        "sensorUrl": sensor_url,
        "environmentFile": str(env_output),
    }


def main() -> int:
    """Provision the live identities only with an explicit apply flag."""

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
                    "deviceName": thingsboard_device.DEVICE_NAME,
                    "sensorIndex": thingsboard_device.SENSOR_INDEX,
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
