"""Shared fixtures for the per-owner sensor-ingestion test files.

One canonical ChirpStack HTTP uplink and one bound settings object back the contract,
repository, API, InfluxDB history, and deployment suites, so identity and connection
expectations stay in step across the split files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from map.sensor_ingestion.settings import SensorIngestionSettings


REPO_ROOT = Path(__file__).resolve().parents[1]


def uplink_payload() -> dict[str, Any]:
    """Return the canonical ChirpStack HTTP uplink event shared by the ingestion suites."""

    return {
        "deduplicationId": "30270303-19fc-49fc-99a0-0d0d09374a1c",
        "time": "2026-08-20T06:01:02.123456789Z",
        "deviceInfo": {
            "tenantId": "7161e400-2e8f-4b5f-9b04-9481f09ddcbb",
            "tenantName": "IHV",
            "applicationId": "a511c18f-3f42-448d-894e-ebd34ded80de",
            "applicationName": "SDI-12-LS",
            "deviceProfileId": "c5618790-7705-475f-a5ea-5e87816e90ee",
            "deviceProfileName": "SDI-12",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "A8404111F05C5EF9",
            "tags": {"block": "Block 1"},
        },
        "devAddr": "01a2B3c4",
        "adr": True,
        "dr": 3,
        "fCnt": 9921,
        "fPort": 2,
        "confirmed": False,
        "data": "AQID",
        "object": {"BatV": 3.42, "temperature": 19.4},
        "rxInfo": [{"rssi": -91, "snr": 8.5}],
        "txInfo": {"frequency": 902500000},
    }


def ingestion_settings() -> SensorIngestionSettings:
    """Return settings bound to the credential-free Postgres and token values under test."""

    return SensorIngestionSettings.from_env(
        {
            "SENSOR_INGESTION_TOKEN": "integration-secret",
            "SENSOR_INGESTION_POSTGRES_HOST": "postgres",
            "SENSOR_INGESTION_POSTGRES_DATABASE": "ihv-cenic",
            "SENSOR_INGESTION_POSTGRES_USER": "ihv-cenic",
            "SENSOR_INGESTION_POSTGRES_PASSWORD": "database-secret",
        }
    )


__all__ = [
    "REPO_ROOT",
    "ingestion_settings",
    "uplink_payload",
]
