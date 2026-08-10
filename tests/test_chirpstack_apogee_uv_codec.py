"""Protect the active Apogee runtime and retired codec-migration boundaries."""

from __future__ import annotations

from pathlib import Path

from dashboard.chirpstack.apogee_uv_contract import (
    CHIRPSTACK_DEVICE_NAME,
    CHIRPSTACK_DEV_EUI,
    UV_FIELD,
)
from dashboard.chirpstack.audit_apogee_uv import (
    INFLUX_MEASUREMENT,
    THINGSBOARD_FIELD,
    correlate_runtime,
)


def test_deployed_codec_migration_helpers_stay_absent() -> None:
    """Keep completed SE0X and Apogee old-codec transformations retired."""

    retired_sources = (
        Path("dashboard/chirpstack/se0x_codec_compatibility.py"),
        Path("dashboard/chirpstack/sync_apogee_uv_codec.py"),
    )

    assert all(not source.exists() for source in retired_sources)


def test_runtime_correlation_proves_thingsboard_and_reports_influx_block() -> None:
    """Retain current Apogee sink correlation without migration-era codec fixtures."""

    timestamp = "2026-08-04T06:44:50.123456789+00:00"
    timestamp_ms = 1_785_825_890_187
    raw = "0-0.0058 57\r8R6\r\n"
    report = correlate_runtime(
        chirpstack={
            "time": timestamp,
            "fCnt": 76278,
            "deviceInfo": {
                "deviceName": CHIRPSTACK_DEVICE_NAME,
                "devEui": CHIRPSTACK_DEV_EUI,
            },
            "object": {"data_sum": raw, UV_FIELD: -0.0058},
        },
        thingsboard={
            THINGSBOARD_FIELD: [{"ts": timestamp_ms, "value": -0.0058}],
            "data_data_sum": [{"ts": timestamp_ms, "value": raw}],
            "f_cnt": [{"ts": timestamp_ms, "value": 76278}],
        },
        influx_http_status=401,
    )

    assert report["result"] == "codec-and-thingsboard-current-influx-blocked-by-shared-token"
    assert report["influxdb"]["expected_measurement"] == INFLUX_MEASUREMENT
    assert report["checks"]["thingsboard_uv_matches"] is True
