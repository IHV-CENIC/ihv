"""Run the dry-run-first PurpleAir sink provisioning command.

Authenticated ThingsBoard and InfluxDB sink setup belongs to
:mod:`dashboard.purpleair.provisioning_runtime`; literal environment parsing and private file
persistence belong to :mod:`dashboard.purpleair.environment`. This command owns only defaults,
arguments, credential admission, dry-run reporting, applied output, and process exit.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dashboard.purpleair.environment import load_environment_value
from dashboard.purpleair.provisioning_runtime import (
    provision_purpleair_sinks as _provision_purpleair_sinks,
)
from dashboard.purpleair.source import DEFAULT_SENSOR_URL
from dashboard.purpleair import thingsboard_device as _device_profile
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from dashboard.influxdb.influxdb_common import INFLUXDB_CREDENTIALS_PATH


DEFAULT_INFLUXDB_CONFIG = INFLUXDB_CREDENTIALS_PATH
DEFAULT_THINGSBOARD_CONFIG = THINGSBOARD_CREDENTIALS_PATH
DEFAULT_ENV_OUTPUT = Path("tmp/purpleair.env")
DEFAULT_BUCKET_NAME = "ihv"
DEFAULT_INFLUXDB_WRITE_URL = (
    "http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard.svc.cluster.local"
)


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
    report = _provision_purpleair_sinks(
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
