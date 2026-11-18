#!/usr/bin/env python3
"""Correlate and persist Apogee SU-221 runtime evidence across live sinks."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import grpc

from sensors.chirpstack.apogee_uv_contract import (
    CHIRPSTACK_DEV_EUI,
    THINGSBOARD_DEVICE_NAME,
    UV_FIELD,
)
from sensors.chirpstack.apogee_uv_runtime_sources import (
    influx_write_probe as _influx_write_probe,
    latest_thingsboard_telemetry as _latest_thingsboard_telemetry,
)
from sensors.chirpstack.client import load_settings
from sensors.chirpstack.retained_uplinks import latest_retained_uplink
from common.io.json_helpers import run_json_report_command
from common.values.time_helpers import rfc3339_timestamp_ms, utc_now_iso
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


THINGSBOARD_FIELD = f"data_{UV_FIELD}"
INFLUX_MEASUREMENT = f"device_frmpayload_data_{UV_FIELD}"
MAX_THINGSBOARD_LAG_MS = 1000


def _latest_value(payload: dict[str, Any], key: str) -> dict[str, Any] | None:
    """Return one latest ThingsBoard value object when present."""

    values = payload.get(key)
    if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], dict):
        return None
    return values[0]


def _timestamp_correlates(row: dict[str, Any] | None, event_ts: int | None) -> bool:
    """Accept one bounded non-negative ChirpStack-to-ThingsBoard delivery lag."""

    if row is None or event_ts is None or not isinstance(row.get("ts"), int):
        return False
    return 0 <= row["ts"] - event_ts <= MAX_THINGSBOARD_LAG_MS


def correlate_runtime(
    *,
    chirpstack: dict[str, Any],
    thingsboard: dict[str, Any],
    influx_http_status: int,
) -> dict[str, Any]:
    """Correlate canonical decoding and sink delivery without exposing credentials."""

    decoded = chirpstack.get("object")
    if not isinstance(decoded, dict):
        decoded = {}
    event_time = chirpstack.get("time")
    event_ts = rfc3339_timestamp_ms(event_time) if isinstance(event_time, str) else None
    uv_value = decoded.get(UV_FIELD)
    raw_value = decoded.get("data_sum")
    frame_counter = chirpstack.get("fCnt")
    tb_uv = _latest_value(thingsboard, THINGSBOARD_FIELD)
    tb_raw = _latest_value(thingsboard, "data_data_sum")
    tb_counter = _latest_value(thingsboard, "f_cnt")
    checks = {
        "chirpstack_has_canonical_uv": isinstance(uv_value, (int, float)),
        "thingsboard_uv_matches": (
            tb_uv is not None
            and _timestamp_correlates(tb_uv, event_ts)
            and tb_uv.get("value") == uv_value
        ),
        "thingsboard_raw_matches": (
            tb_raw is not None
            and _timestamp_correlates(tb_raw, event_ts)
            and tb_raw.get("value") == raw_value
        ),
        "thingsboard_frame_counter_matches": (
            tb_counter is not None
            and _timestamp_correlates(tb_counter, event_ts)
            and int(tb_counter.get("value", -1)) == frame_counter
        ),
        "influx_write_token_authorized": influx_http_status == 204,
    }
    codec_and_thingsboard_ok = all(
        checks[key]
        for key in (
            "chirpstack_has_canonical_uv",
            "thingsboard_uv_matches",
            "thingsboard_raw_matches",
            "thingsboard_frame_counter_matches",
        )
    )
    if codec_and_thingsboard_ok and influx_http_status == 204:
        result = "codec-and-both-sinks-current"
    elif codec_and_thingsboard_ok and influx_http_status == 401:
        result = "codec-and-thingsboard-current-influx-blocked-by-shared-token"
    else:
        result = "runtime-verification-incomplete"
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "device": {
            "chirpstack_name": chirpstack.get("deviceInfo", {}).get("deviceName"),
            "thingsboard_name": THINGSBOARD_DEVICE_NAME,
            "dev_eui": CHIRPSTACK_DEV_EUI,
        },
        "uplink": {
            "time": event_time,
            "f_cnt": frame_counter,
            "raw_data_sum": raw_value,
            UV_FIELD: uv_value,
        },
        "thingsboard": {
            "canonical_key": THINGSBOARD_FIELD,
            "maximum_accepted_delivery_lag_ms": MAX_THINGSBOARD_LAG_MS,
            "canonical_latest": tb_uv,
            "raw_latest": tb_raw,
            "frame_counter_latest": tb_counter,
        },
        "influxdb": {
            "expected_measurement": INFLUX_MEASUREMENT,
            "configured_token_probe_http_status": influx_http_status,
            "write_verified": influx_http_status == 204,
        },
        "checks": checks,
        "result": result,
    }


def main() -> int:
    """Collect and persist a credential-free current runtime audit."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--thingsboard-config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("tmp/tasks/sensors/chirpstack/evidence/apogee-uv-runtime-audit.json"),
    )
    args = parser.parse_args()

    def collect_report() -> dict[str, Any]:
        """Collect each live sink through one shared ChirpStack settings object."""

        settings = load_settings(args.env_file)
        chirpstack = latest_retained_uplink(
            settings,
            dev_eui=CHIRPSTACK_DEV_EUI,
            timeout_seconds=5,
            ordering="milliseconds",
        )
        if chirpstack is None:
            raise ValueError("ChirpStack retained no Apogee uplink event")
        return correlate_runtime(
            chirpstack=chirpstack,
            thingsboard=_latest_thingsboard_telemetry(args.thingsboard_config),
            influx_http_status=_influx_write_probe(settings),
        )

    return run_json_report_command(
        collect_report,
        output_path=args.report,
        failure_prefix=f"{THINGSBOARD_DEVICE_NAME} runtime audit failed",
        handled_errors=(grpc.RpcError, OSError, ValueError),
    )


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "INFLUX_MEASUREMENT",
    "THINGSBOARD_FIELD",
    "correlate_runtime",
]
