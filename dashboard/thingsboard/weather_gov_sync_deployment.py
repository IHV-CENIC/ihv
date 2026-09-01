"""Deploy the least-privilege Weather.gov collector to Kubernetes.

This module owns ConfigMap source staging, temporary device-token handling, Secret rendering,
and CronJob application. The provisioning command supplies the token but does not implement
cluster transport or retain secret material.
"""

from __future__ import annotations

import os
from pathlib import Path
import tempfile

from dashboard import kubectl_transport


NAMESPACE = "ihv-cenic"
CONFIG_MAP_NAME = "ihv-weather-gov-observation-sync"
SECRET_NAME = "ihv-weather-gov-reference"
ENVIRONMENTAL_SOURCE_HTTP_PATH = Path(__file__).parents[1] / "environmental_source_http.py"
GEOGRAPHIC_DISTANCE_SOURCE_PATH = (
    Path(__file__).parents[2] / "scripts" / "geographic_distance.py"
)
JSON_HELPERS_SOURCE_PATH = Path(__file__).parents[2] / "scripts" / "json_helpers.py"
NUMERIC_VALUES_SOURCE_PATH = Path(__file__).parents[2] / "scripts" / "numeric_values.py"
TIME_HELPERS_SOURCE_PATH = Path(__file__).parents[2] / "scripts" / "time_helpers.py"
SYNC_SCRIPT_PATH = Path(__file__).with_name("weather_gov_observation_sync.py")
OBSERVATION_SOURCE_PATH = Path(__file__).with_name("weather_gov_observations.py")
OBSERVATION_PAGE_SOURCE_PATH = Path(__file__).with_name("weather_gov_observation_pages.py")
STATION_SOURCE_PATH = Path(__file__).with_name("weather_gov_station.py")
TELEMETRY_ADAPTER_SOURCE_PATH = Path(__file__).with_name("weather_gov_telemetry.py")
TELEMETRY_BATCH_SOURCE_PATH = Path(__file__).with_name("thingsboard_telemetry_batches.py")
THINGSBOARD_TRANSPORT_SOURCE_PATH = Path(__file__).with_name("thingsboard_transport.py")
DEVICE_TELEMETRY_SOURCE_PATH = Path(__file__).with_name("thingsboard_device_telemetry.py")
CRONJOB_MANIFEST_PATH = Path(__file__).with_name("k8s") / "weather-gov-observation-sync.yaml"


def deploy_sync(*, token: str, namespace: str = NAMESPACE) -> None:
    """Deploy package sources, the device-token Secret, and the hourly CronJob.

    The token is written to a mode-``0600`` temporary file only for kubectl Secret rendering.
    The file is removed even when rendering or application fails.

    Args:
        token: Dedicated ThingsBoard device access token written only to the Secret.
        namespace: Kubernetes namespace receiving the collector resources.

    Raises:
        OSError: If the temporary token file cannot be created, protected, or removed.
        subprocess.CalledProcessError: If any kubectl operation fails.
    """

    config_map = kubectl_transport.run(
        [
            "-n",
            namespace,
            "create",
            "configmap",
            CONFIG_MAP_NAME,
            (f"--from-file=environmental_source_http.py={ENVIRONMENTAL_SOURCE_HTTP_PATH}"),
            f"--from-file=geographic_distance.py={GEOGRAPHIC_DISTANCE_SOURCE_PATH}",
            f"--from-file=json_helpers.py={JSON_HELPERS_SOURCE_PATH}",
            f"--from-file=numeric_values.py={NUMERIC_VALUES_SOURCE_PATH}",
            f"--from-file=time_helpers.py={TIME_HELPERS_SOURCE_PATH}",
            f"--from-file=weather_gov_observation_sync.py={SYNC_SCRIPT_PATH}",
            f"--from-file=weather_gov_observations.py={OBSERVATION_SOURCE_PATH}",
            f"--from-file=weather_gov_observation_pages.py={OBSERVATION_PAGE_SOURCE_PATH}",
            f"--from-file=weather_gov_station.py={STATION_SOURCE_PATH}",
            f"--from-file=weather_gov_telemetry.py={TELEMETRY_ADAPTER_SOURCE_PATH}",
            f"--from-file=thingsboard_telemetry_batches.py={TELEMETRY_BATCH_SOURCE_PATH}",
            f"--from-file=thingsboard_transport.py={THINGSBOARD_TRANSPORT_SOURCE_PATH}",
            f"--from-file=thingsboard_device_telemetry.py={DEVICE_TELEMETRY_SOURCE_PATH}",
            "--dry-run=client",
            "-o",
            "yaml",
        ]
    )
    kubectl_transport.apply_rendered_manifest(config_map)

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="ihv-weather-gov-token-",
            delete=False,
        ) as temporary:
            temporary.write(token)
            temporary_path = temporary.name
        os.chmod(temporary_path, 0o600)
        secret = kubectl_transport.run(
            [
                "-n",
                namespace,
                "create",
                "secret",
                "generic",
                SECRET_NAME,
                f"--from-file=thingsboard-device-token={temporary_path}",
                "--dry-run=client",
                "-o",
                "yaml",
            ]
        )
        kubectl_transport.apply_rendered_manifest(secret)
    finally:
        if temporary_path is not None:
            Path(temporary_path).unlink(missing_ok=True)

    kubectl_transport.run(["apply", "-f", str(CRONJOB_MANIFEST_PATH)])


__all__ = [
    "CONFIG_MAP_NAME",
    "CRONJOB_MANIFEST_PATH",
    "DEVICE_TELEMETRY_SOURCE_PATH",
    "ENVIRONMENTAL_SOURCE_HTTP_PATH",
    "GEOGRAPHIC_DISTANCE_SOURCE_PATH",
    "JSON_HELPERS_SOURCE_PATH",
    "NAMESPACE",
    "NUMERIC_VALUES_SOURCE_PATH",
    "OBSERVATION_PAGE_SOURCE_PATH",
    "OBSERVATION_SOURCE_PATH",
    "SECRET_NAME",
    "STATION_SOURCE_PATH",
    "SYNC_SCRIPT_PATH",
    "TELEMETRY_ADAPTER_SOURCE_PATH",
    "TELEMETRY_BATCH_SOURCE_PATH",
    "TIME_HELPERS_SOURCE_PATH",
    "THINGSBOARD_TRANSPORT_SOURCE_PATH",
    "deploy_sync",
]
