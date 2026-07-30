"""Provision the least-privilege Weather.gov reference-device sync."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    entity_id_from_value,
    load_authenticated_session,
    session_request,
)
from dashboard.thingsboard.weather_gov_station import (
    REFERENCE_STATION_ID,
    VINEYARD_LATITUDE,
    VINEYARD_LONGITUDE,
    WeatherStation,
    resolve_nearest_station,
)


DEVICE_NAME = "NWS KSTS Reference"
DEVICE_LABEL = "KSTS — Santa Rosa/Sonoma County Airport"
DEVICE_TYPE = "default"
NAMESPACE = "ihv-cenic"
CONFIG_MAP_NAME = "ihv-weather-gov-observation-sync"
SECRET_NAME = "ihv-weather-gov-reference"
REPO_ROOT = Path(__file__).resolve().parents[2]
SYNC_SCRIPT_PATH = Path(__file__).with_name("weather_gov_observation_sync.py")
OBSERVATION_SOURCE_PATH = Path(__file__).with_name("weather_gov_observations.py")
STATION_SOURCE_PATH = Path(__file__).with_name("weather_gov_station.py")
TELEMETRY_ADAPTER_SOURCE_PATH = Path(__file__).with_name("weather_gov_telemetry.py")
DEVICE_TELEMETRY_SOURCE_PATH = Path(__file__).with_name("thingsboard_device_telemetry.py")
CRONJOB_MANIFEST_PATH = Path(__file__).with_name("k8s") / "weather-gov-observation-sync.yaml"


def find_device(
    session: ThingsBoardSession,
    device_name: str = DEVICE_NAME,
) -> dict[str, Any] | None:
    """Return an exact tenant device match, or ``None`` when it does not exist."""

    try:
        payload = session_request(
            session,
            path=f"/api/tenant/devices?deviceName={quote(device_name, safe='')}",
            method="GET",
        )
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if payload is None:
        return None
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard exact-device lookup did not return an object")
    return payload


def create_device(session: ThingsBoardSession) -> dict[str, Any]:
    """Create the dedicated reference station device."""

    payload = session_request(
        session,
        path="/api/device",
        method="POST",
        payload={
            "name": DEVICE_NAME,
            "type": DEVICE_TYPE,
            "label": DEVICE_LABEL,
            "additionalInfo": {
                "gateway": False,
                "overwriteActivityTime": False,
                "description": (
                    "Hourly archive of api.weather.gov KSTS observations for vineyard "
                    "comparison dashboards."
                ),
            },
        },
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard device creation did not return an object")
    return payload


def ensure_device(session: ThingsBoardSession) -> tuple[dict[str, Any], bool]:
    """Return the idempotently provisioned reference device and whether it was created."""

    existing = find_device(session)
    if existing is not None:
        return existing, False
    return create_device(session), True


def device_id(device: dict[str, Any]) -> str:
    """Extract a required ThingsBoard device ID."""

    identifier = entity_id_from_value(device.get("id"))
    if identifier is None:
        raise ValueError("ThingsBoard reference device has no ID")
    return identifier


def update_station_attributes(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
    station: WeatherStation,
) -> None:
    """Persist source and distance provenance as server attributes."""

    session_request(
        session,
        path=(f"/api/plugins/telemetry/DEVICE/{current_device_id}/attributes/SERVER_SCOPE"),
        method="POST",
        payload={
            "dataSource": "https://api.weather.gov",
            "weatherGovStationId": station.station_id,
            "weatherGovStationName": station.name,
            "stationLatitude": station.latitude,
            "stationLongitude": station.longitude,
            "vineyardLatitude": VINEYARD_LATITUDE,
            "vineyardLongitude": VINEYARD_LONGITUDE,
            "distanceKm": round(station.distance_km, 3),
            "temperatureUnit": "degC",
            "syncLookbackDays": 8,
        },
    )


def access_token(session: ThingsBoardSession, *, current_device_id: str) -> str:
    """Read the dedicated device's HTTP access token without logging it."""

    credentials = session_request(
        session,
        path=f"/api/device/{current_device_id}/credentials",
        method="GET",
    )
    if not isinstance(credentials, dict):
        raise ValueError("ThingsBoard device credentials response is not an object")
    token = credentials.get("credentialsId")
    if credentials.get("credentialsType") != "ACCESS_TOKEN" or not isinstance(token, str):
        raise ValueError("ThingsBoard reference device does not use an access token")
    return token


def ensure_device_public(
    session: ThingsBoardSession,
    *,
    current_device_id: str,
) -> bool:
    """Assign the public-source reference device to ThingsBoard's Public customer."""

    info = session_request(
        session,
        path=f"/api/device/info/{current_device_id}",
        method="GET",
    )
    if not isinstance(info, dict):
        raise ValueError("ThingsBoard device-info response is not an object")
    if info.get("customerIsPublic") is True:
        return False
    session_request(
        session,
        path=f"/api/customer/public/device/{current_device_id}",
        method="POST",
    )
    return True


def _run_kubectl(args: list[str], *, input_text: str | None = None) -> str:
    """Run one bounded kubectl operation and return stdout."""

    result = subprocess.run(
        ["kubectl", *args],
        check=True,
        capture_output=True,
        text=True,
        input=input_text,
    )
    return result.stdout


def _apply_rendered_manifest(manifest: str) -> None:
    """Apply one generated Kubernetes manifest without logging secret material."""

    _run_kubectl(["apply", "-f", "-"], input_text=manifest)


def deploy_sync(*, token: str, namespace: str = NAMESPACE) -> None:
    """Deploy package sources, device-token Secret, and hourly CronJob.

    Args:
        token: Dedicated ThingsBoard device access token written only to the Secret.
        namespace: Kubernetes namespace receiving the collector resources.
    """

    config_map = _run_kubectl(
        [
            "-n",
            namespace,
            "create",
            "configmap",
            CONFIG_MAP_NAME,
            f"--from-file=weather_gov_observation_sync.py={SYNC_SCRIPT_PATH}",
            f"--from-file=weather_gov_observations.py={OBSERVATION_SOURCE_PATH}",
            f"--from-file=weather_gov_station.py={STATION_SOURCE_PATH}",
            f"--from-file=weather_gov_telemetry.py={TELEMETRY_ADAPTER_SOURCE_PATH}",
            (f"--from-file=thingsboard_device_telemetry.py={DEVICE_TELEMETRY_SOURCE_PATH}"),
            "--dry-run=client",
            "-o",
            "yaml",
        ]
    )
    _apply_rendered_manifest(config_map)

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
        secret = _run_kubectl(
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
        _apply_rendered_manifest(secret)
    finally:
        if temporary_path is not None:
            Path(temporary_path).unlink(missing_ok=True)

    _run_kubectl(["apply", "-f", str(CRONJOB_MANIFEST_PATH)])


def main() -> int:
    """Resolve station provenance, then optionally provision and deploy the sync."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--namespace", default=NAMESPACE)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--make-public",
        action="store_true",
        help="Expose the public Weather.gov reference device to a public dashboard",
    )
    args = parser.parse_args()
    if args.make_public and not args.apply:
        parser.error("--make-public requires --apply")

    station = resolve_nearest_station()
    if station.station_id != REFERENCE_STATION_ID:
        raise ValueError(
            f"Nearest Weather.gov station changed from {REFERENCE_STATION_ID} "
            f"to {station.station_id}; review the dashboard binding before deployment"
        )
    report: dict[str, Any] = {
        "stationId": station.station_id,
        "stationName": station.name,
        "distanceKm": round(station.distance_km, 3),
        "deviceName": DEVICE_NAME,
        "apply": args.apply,
    }
    if args.apply:
        session = load_authenticated_session(args.config)
        device, created = ensure_device(session)
        current_device_id = device_id(device)
        update_station_attributes(
            session,
            current_device_id=current_device_id,
            station=station,
        )
        public_assignment_created = (
            ensure_device_public(session, current_device_id=current_device_id)
            if args.make_public
            else False
        )
        deploy_sync(
            token=access_token(session, current_device_id=current_device_id),
            namespace=args.namespace,
        )
        report.update(
            {
                "deviceId": current_device_id,
                "deviceCreated": created,
                "cronJob": "ihv-weather-gov-observation-sync",
                "namespace": args.namespace,
                "public": args.make_public,
                "publicAssignmentCreated": public_assignment_created,
            }
        )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
