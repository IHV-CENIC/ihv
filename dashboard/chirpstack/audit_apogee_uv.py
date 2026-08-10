#!/usr/bin/env python3
"""Audit Apogee SU-221 decoding across ChirpStack and its live sinks."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any
from urllib.parse import urlencode

import grpc
from chirpstack_api.api import internal_pb2, internal_pb2_grpc

from dashboard.chirpstack.apogee_uv_contract import (
    CHIRPSTACK_DEV_EUI,
    THINGSBOARD_DEVICE_NAME,
    UV_FIELD,
)
from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings, load_settings
from dashboard.chirpstack.sync_influxdb_integration_token import (
    InfluxIntegrationSynchronizer,
    probe_v2_token,
)
from dashboard.thingsboard.thingsboard_api import (
    load_authenticated_session,
    session_request,
)
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    fetch_device_infos,
)
from scripts.json_helpers import write_json


THINGSBOARD_FIELD = f"data_{UV_FIELD}"
INFLUX_MEASUREMENT = f"device_frmpayload_data_{UV_FIELD}"
MAX_THINGSBOARD_LAG_MS = 1000


def _timestamp_ms(value: str) -> int:
    """Convert one RFC 3339 timestamp to Unix milliseconds."""

    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


def latest_chirpstack_uplink(
    settings: ChirpStackSettings,
    *,
    timeout_seconds: float = 5,
) -> dict[str, Any]:
    """Read the newest retained uplink from ChirpStack's device event stream."""

    client = ChirpStackClient(settings)
    internal = internal_pb2_grpc.InternalServiceStub(client.channel)
    latest: dict[str, Any] | None = None
    try:
        stream = internal.StreamDeviceEvents(
            internal_pb2.StreamDeviceEventsRequest(dev_eui=CHIRPSTACK_DEV_EUI),
            metadata=settings.metadata,
            timeout=timeout_seconds,
        )
        for item in stream:
            if item.description != "up":
                continue
            event = json.loads(item.body)
            if not isinstance(event, dict) or not isinstance(event.get("time"), str):
                continue
            if latest is None or _timestamp_ms(event["time"]) > _timestamp_ms(latest["time"]):
                latest = event
    except grpc.RpcError as error:
        if error.code() != grpc.StatusCode.DEADLINE_EXCEEDED:
            raise
    if latest is None:
        raise ValueError("ChirpStack retained no Apogee uplink event")
    return latest


def latest_thingsboard_telemetry(config_path: Path) -> dict[str, Any]:
    """Read the latest raw, canonical, and frame-counter telemetry values."""

    session = load_authenticated_session(config_path)
    matches = [
        item
        for item in fetch_device_infos(session, page_size=100)
        if item.get("name") == THINGSBOARD_DEVICE_NAME
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one ThingsBoard {THINGSBOARD_DEVICE_NAME} device, found {len(matches)}"
        )
    current_id = device_id(matches[0])
    if current_id is None:
        raise ValueError(f"ThingsBoard {THINGSBOARD_DEVICE_NAME} device has no ID")
    keys = ("data_data_sum", THINGSBOARD_FIELD, "f_cnt")
    query = urlencode({"keys": ",".join(keys), "useStrictDataTypes": "true"})
    payload = session_request(
        session,
        path=f"/api/plugins/telemetry/DEVICE/{current_id}/values/timeseries?{query}",
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard returned a non-object telemetry payload")
    return payload


def influx_write_probe(settings: ChirpStackSettings) -> int:
    """Probe the configured SDI-12-LS InfluxDB token without writing a point."""

    integrations = [
        item
        for name, item in InfluxIntegrationSynchronizer(settings).integrations()
        if name == "SDI-12-LS"
    ]
    if len(integrations) != 1:
        raise ValueError(
            f"Expected one SDI-12-LS InfluxDB integration, found {len(integrations)}"
        )
    return probe_v2_token(integrations[0], token=integrations[0].token)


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
    event_ts = _timestamp_ms(event_time) if isinstance(event_time, str) else None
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
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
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
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("dashboard/chirpstack/reconciliation/apogee-uv-runtime-audit.json"),
    )
    args = parser.parse_args()
    try:
        settings = load_settings(args.env_file)
        report = correlate_runtime(
            chirpstack=latest_chirpstack_uplink(settings),
            thingsboard=latest_thingsboard_telemetry(args.thingsboard_config),
            influx_http_status=influx_write_probe(settings),
        )
    except (grpc.RpcError, OSError, ValueError) as error:
        print(f"{THINGSBOARD_DEVICE_NAME} runtime audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "INFLUX_MEASUREMENT",
    "THINGSBOARD_FIELD",
    "correlate_runtime",
    "influx_write_probe",
    "latest_chirpstack_uplink",
    "latest_thingsboard_telemetry",
]
