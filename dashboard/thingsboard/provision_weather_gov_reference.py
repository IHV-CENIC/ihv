"""Compose Weather.gov station, reference-device, and collector deployment owners."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard import weather_gov_reference_device as reference_device
from dashboard.thingsboard import weather_gov_station as station_policy
from dashboard.thingsboard import weather_gov_sync_deployment as sync_deployment
from dashboard.thingsboard.thingsboard_api import load_authenticated_session


def main() -> int:
    """Resolve station provenance, then optionally provision and deploy the sync.

    Returns:
        Process-style success code after printing the dry-run or applied report.

    Raises:
        ValueError: If the resolved reference station changes unexpectedly or an owner returns
            a malformed ThingsBoard contract.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--namespace", default=sync_deployment.NAMESPACE)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--make-public",
        action="store_true",
        help="Expose the public Weather.gov reference device to a public dashboard",
    )
    args = parser.parse_args()
    if args.make_public and not args.apply:
        parser.error("--make-public requires --apply")

    station = station_policy.resolve_nearest_station()
    if station.station_id != station_policy.REFERENCE_STATION_ID:
        raise ValueError(
            f"Nearest Weather.gov station changed from {station_policy.REFERENCE_STATION_ID} "
            f"to {station.station_id}; review the dashboard binding before deployment"
        )
    report: dict[str, Any] = {
        "stationId": station.station_id,
        "stationName": station.name,
        "distanceKm": round(station.distance_km, 3),
        "deviceName": reference_device.DEVICE_NAME,
        "apply": args.apply,
    }
    if args.apply:
        session = load_authenticated_session(args.config)
        device, created = reference_device.ensure_device(session)
        current_device_id = reference_device.device_id(device)
        reference_device.update_station_attributes(
            session,
            current_device_id=current_device_id,
            station=station,
        )
        public_assignment_created = (
            reference_device.ensure_device_public(
                session,
                current_device_id=current_device_id,
            )
            if args.make_public
            else False
        )
        sync_deployment.deploy_sync(
            token=reference_device.access_token(
                session,
                current_device_id=current_device_id,
            ),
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
